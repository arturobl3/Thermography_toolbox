// Records a pulse-thermography sequence with the WIC camera and triggers the
// halogen lamps through the Pico relay (acquisition/pico_firmware).
//
// Output: <repo>/data/<session_name>/ (or --data-dir <dir>/<session_name>/)
//   calibrated/<n>.bin   uint16  counts after the license calibration (the only output
//                                by default; --save adds the two below)
//   raw/<n>.bin          uint16  raw sensor counts                       (--save raw,...)
//   temperature/<n>.bin  float32 degrees C, biased up to ~-8 C           (--save ...,temperature)
//   frames.csv           frame, time_s, sensor_temp_c, lamp_on (one row per frame)
//   session.txt          camera settings and run summary
//
// `thermography --lamp-cont` and `--lamp-flash` drive the lamps only (no camera, no
// recording) until Ctrl+C or for at most 5 min, to position the lamps and check for
// reflections in `preview`. Flashing heats the lamps and the sample far less than
// continuous light, but its 0.8 s breaks are too short to end a stretch, so it has the
// same 5 min limit.

#include <wic/calibrationdata.h>
#include <wic/camerafinder.h>
#include <wic/framegrabber.h>
#include <wic/wic.h>

#include "picoserial.h"
#include "wicsetup.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdlib>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#ifndef WIC_LICENSE_PATH
#define WIC_LICENSE_PATH ""  // set by CMakeLists.txt
#endif
#ifndef DATA_DIR
#define DATA_DIR ""  // set by CMakeLists.txt: <repo>/data
#endif

namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

namespace {

constexpr int kSensorTempRefreshFrames = 15;  // re-read sensor temperature this often
// Lamp caps, mirroring pico_firmware/main.py so a bad schedule fails before the camera opens.
constexpr int kMaxOnStretchSec = 300;         // MAX_ON_STRETCH_SEC: longest continuous on-time
constexpr int kMinBreakSec = 5;               // MIN_BREAK_MS / 1000: shorter breaks don't count
constexpr int kMaxHeatingSec = 900;           // MAX_HEATING_SEC: total on-time of one command
constexpr int kMaxPatternSpanSec = 1800;      // MAX_PATTERN_SPAN_SEC
constexpr long long kMinPhaseMs = 200;        // shortest on or off phase of a pattern
constexpr int kPongGraceSec = 5;              // extra wait for "pong" after heating should end
constexpr auto kLampReplyTimeout = std::chrono::milliseconds(1000);  // reply to lamp on/off
constexpr auto kLampKeepalive = std::chrono::seconds(1);    // --lamp-cont: repeat "lamp on" this often
constexpr auto kPicoLostAfter = std::chrono::seconds(3);    // the Pico's own keepalive limit
constexpr auto kFlashPeriod = std::chrono::seconds(1);      // --lamp-flash: one flash per second
constexpr auto kFlashOn = std::chrono::milliseconds(200);   // ... with the lamps on for 200 ms

// Lamps without a recording: --lamp-cont, --lamp-flash, or neither.
enum class LampMode { Off, Continuous, Flash };

struct Options {
    int frameCount = 0;
    std::string sessionName;
    int heatingStartFrame = 0;
    int heatingDurationSec = 0;
    std::string licensePath = WIC_LICENSE_PATH;
    std::string dataDir = DATA_DIR;
    std::string rangeName = "low";
    std::string nucMode = "manual";
    LampMode lampMode = LampMode::Off;  // --lamp-cont / --lamp-flash: lamps only, nothing recorded
    std::string illumSpec;              // --illum: cont:SEC | square:PERIOD:DUTY:TOTAL | train:ON:OFF:COUNT
    int fastFrames = 0;                 // --fast: frames saved every frame; after them, decimate (0 = all)
    int everyN = 1;                     // --every: save one of every N frames after --fast
    bool probe = false;                 // --probe: no recording, print calibrated DN statistics per frame
    int probeFrames = 60;
    int probeRoi[4] = {0, 0, 0, 0};     // --roi row0,row1,col0,col1 (0,0,0,0 = whole frame)
    std::string probeDump;              // --dump: write the last calibrated frame here
    bool saveRaw = false;               // --save: which outputs to write per saved frame
    bool saveCalibrated = true;
    bool saveTemperature = false;
};

void printUsage(const char* prog) {
    std::cerr
        << "Usage: " << prog
        << " <frame_count> <session_name> <heating_start_frame> <heating_duration_sec> [options]\n"
        << "       " << prog << " --lamp-cont | --lamp-flash\n"
        << "\n"
        << "--lamp-cont lights the lamps continuously until Ctrl+C or for 5 min at most;\n"
        << "--lamp-flash flashes them for as long\n"
        << "at 1 Hz (200 ms on, 800 ms off). Neither uses the camera: use them to position the\n"
        << "lamps and to check for reflections in preview. Flashing heats the lamps and the\n"
        << "sample much less than --lamp-cont. If this program stops without switching them\n"
        << "off, the Pico does so within 3 s.\n"
        << "\n"
        << "Options:\n"
        << "  --license <file>    WIC license (.wlic). Default:\n"
        << "                      " << WIC_LICENSE_PATH << "\n"
        << "  --data-dir <dir>    Where session folders are created. Default:\n"
        << "                      " << DATA_DIR << "\n"
        << "  --range low|high   Temperature range, low = -25..120 C (default: low)\n"
        << "  --nuc manual|auto   manual: one flat-field correction before recording and the\n"
        << "                      shutter stays open (default). auto: the camera may close\n"
        << "                      the shutter on its own during the recording.\n"
        << "  --illum <spec>      Lamp pattern instead of the continuous pulse:\n"
        << "                        square:<period_s>:<duty_%>:<total_s>  e.g. square:8:50:240, square:6:50:288\n"
        << "                        train:<on_s>:<off_s>:<count>          e.g. train:30:30:8, train:1.5:1.5:96\n"
        << "                      pattern times take decimals (ms resolution, phases >= 0.2 s).\n"
        << "                      Off phases under 5 s don't break a stretch, and no stretch may\n"
        << "                      exceed 300 s (MAX_ON_STRETCH_SEC); the Pico caps one command at\n"
        << "                      900 s of lamp-on time (MAX_HEATING_SEC) and a pattern at 1800 s\n"
        << "                      (MAX_PATTERN_SPAN_SEC).\n"
        << "                      The Pico runs the pattern itself and answers 'pong' when it ends;\n"
        << "                      lamp_on in frames.csv is the requested relay state at that frame.\n"
        << "  --fast <frames>     Save every frame up to this frame index (default: all frames).\n"
        << "  --every <n>         After --fast, save one of every n-th frame: long cooling tails\n"
        << "                      at a low rate, e.g. --fast 9000 --every 10 keeps 30 fps for the\n"
        << "                      first 300 s and 3 fps for the rest.\n"
        << "  --save <list>       Outputs written per saved frame, comma-separated from\n"
        << "                      calibrated, raw, temperature (default: calibrated, 0.66 MB per\n"
        << "                      frame; all three take 2.6 MB).\n"
        << "  --probe [frames]    No recording: set the camera up as for a recording (license,\n"
        << "                      range, lens, manual NUC, startup flat-field) and print\n"
        << "                      calibrated DN statistics per frame, so the sample's brightness\n"
        << "                      level can be checked between heats. Default 60 frames.\n"
        << "                      Options --roi and --dump apply to it.\n"
        << "  --roi r0,r1,c0,c1   Probe region (rows/columns of the 512x640 frame).\n"
        << "  --dump <file.bin>   Probe: write the last calibrated frame (uint16) to this file.\n"
        << "\n"
        << "heating_duration_sec = 0 records without heating.\n";
}

bool parseDouble(const std::string& text, double& out) {
    try {
        size_t used = 0;
        out = std::stod(text, &used);
        return used == text.size() && std::isfinite(out) && out >= 0.0;
    } catch (...) {
        return false;
    }
}

bool parseInt(const std::string& text, int& out) {
    try {
        size_t used = 0;
        out = std::stoi(text, &used);
        return used == text.size();
    } catch (...) {
        return false;
    }
}

bool parseArgs(int argc, char* argv[], Options& opt) {
    std::vector<std::string> positional;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "--help" || arg == "-h") return false;
        if (arg == "--lamp-cont" || arg == "--lamp-flash") {
            if (opt.lampMode != LampMode::Off) {
                std::cerr << "[ERROR] --lamp-cont and --lamp-flash are exclusive\n";
                return false;
            }
            opt.lampMode = (arg == "--lamp-cont") ? LampMode::Continuous : LampMode::Flash;
            continue;
        }
        if (arg == "--probe") {
            opt.probe = true;
            int frames = 0;
            if (i + 1 < argc && parseInt(argv[i + 1], frames) && frames > 0) {
                opt.probeFrames = frames;
                ++i;
            }
            continue;
        }
        if (arg == "--illum" || arg == "--fast" || arg == "--every" || arg == "--roi" ||
            arg == "--dump" || arg == "--save") {
            if (i + 1 >= argc) {
                std::cerr << "[ERROR] " << arg << " needs a value\n";
                return false;
            }
            const std::string value = argv[++i];
            if (arg == "--illum") opt.illumSpec = value;
            if (arg == "--dump") opt.probeDump = value;
            if (arg == "--save") {
                opt.saveRaw = opt.saveCalibrated = opt.saveTemperature = false;
                size_t pos = 0;
                while (pos <= value.size()) {
                    const size_t comma = value.find(',', pos);
                    const std::string token =
                        value.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
                    if (token == "raw") {
                        opt.saveRaw = true;
                    } else if (token == "calibrated") {
                        opt.saveCalibrated = true;
                    } else if (token == "temperature") {
                        opt.saveTemperature = true;
                    } else {
                        std::cerr << "[ERROR] --save takes calibrated, raw and/or temperature, "
                                     "comma-separated; got '" << token << "'\n";
                        return false;
                    }
                    if (comma == std::string::npos) break;
                    pos = comma + 1;
                }
            }
            if (arg == "--fast" && !parseInt(value, opt.fastFrames)) {
                std::cerr << "[ERROR] --fast needs an integer\n";
                return false;
            }
            if (arg == "--every" && (!parseInt(value, opt.everyN) || opt.everyN < 1)) {
                std::cerr << "[ERROR] --every needs an integer >= 1\n";
                return false;
            }
            if (arg == "--roi") {
                size_t pos = 0;
                for (int k = 0; k < 4; ++k) {
                    const size_t comma = value.find(',', pos);
                    const std::string token =
                        value.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos);
                    if (!parseInt(token, opt.probeRoi[k])) {
                        std::cerr << "[ERROR] --roi needs four integers: row0,row1,col0,col1\n";
                        return false;
                    }
                    pos = comma == std::string::npos ? value.size() : comma + 1;
                }
            }
            continue;
        }
        if (arg == "--license" || arg == "--data-dir" || arg == "--range" || arg == "--nuc") {
            if (i + 1 >= argc) {
                std::cerr << "[ERROR] " << arg << " needs a value\n";
                return false;
            }
            const std::string value = argv[++i];
            if (arg == "--license") opt.licensePath = value;
            if (arg == "--data-dir") opt.dataDir = value;
            if (arg == "--range") opt.rangeName = value;
            if (arg == "--nuc") opt.nucMode = value;
        } else if (arg.rfind("--", 0) == 0) {
            std::cerr << "[ERROR] Unknown option " << arg << "\n";
            return false;
        } else {
            positional.push_back(arg);
        }
    }

    if (opt.lampMode != LampMode::Off) {
        if (!positional.empty()) {
            std::cerr << "[ERROR] --lamp-cont and --lamp-flash take no other arguments\n";
            return false;
        }
        return true;
    }
    if (opt.probe) {
        if (!positional.empty()) {
            std::cerr << "[ERROR] --probe takes no positional arguments; it records nothing\n";
            return false;
        }
        if (opt.licensePath.empty()) {
            std::cerr << "[ERROR] No license file: pass --license <file>\n";
            return false;
        }
        return true;
    }
    if (positional.size() != 4) return false;
    opt.sessionName = positional[1];
    if (!parseInt(positional[0], opt.frameCount) || opt.frameCount <= 0 ||
        !parseInt(positional[2], opt.heatingStartFrame) || opt.heatingStartFrame < 0 ||
        !parseInt(positional[3], opt.heatingDurationSec) || opt.heatingDurationSec < 0) {
        std::cerr << "[ERROR] frame_count must be > 0; heating_start_frame and "
                     "heating_duration_sec must be >= 0 integers\n";
        return false;
    }
    if (opt.heatingDurationSec > kMaxOnStretchSec) {
        std::cerr << "[ERROR] heating_duration_sec > " << kMaxOnStretchSec
                  << " s: the lamps are never on longer than that at a stretch "
                     "(MAX_ON_STRETCH_SEC)\n";
        return false;
    }
    if (opt.rangeName != "low" && opt.rangeName != "high") {
        std::cerr << "[ERROR] --range must be low or high\n";
        return false;
    }
    if (opt.nucMode != "manual" && opt.nucMode != "auto") {
        std::cerr << "[ERROR] --nuc must be manual or auto\n";
        return false;
    }
    if (opt.licensePath.empty()) {
        std::cerr << "[ERROR] No license file: pass --license <file>\n";
        return false;
    }
    if (opt.dataDir.empty()) {
        std::cerr << "[ERROR] No data directory: pass --data-dir <dir>\n";
        return false;
    }
    if (opt.sessionName.find('/') != std::string::npos || opt.sessionName == "." ||
        opt.sessionName == "..") {
        std::cerr << "[ERROR] session_name must be a plain folder name\n";
        return false;
    }
    return true;
}

std::string localTimestamp() {
    const std::time_t now = std::time(nullptr);
    std::ostringstream out;
    out << std::put_time(std::localtime(&now), "%Y-%m-%d %H:%M:%S");
    return out.str();
}

bool writeBinary(const fs::path& path, const void* data, size_t bytes) {
    std::ofstream out(path, std::ios::binary);
    out.write(static_cast<const char*>(data), static_cast<std::streamsize>(bytes));
    return static_cast<bool>(out);
}

enum class Heating { NotRequested, Waiting, On, Done, Failed };

volatile std::sig_atomic_t stopRequested = 0;
void requestStop(int) { stopRequested = 1; }

// Sleeps in slices so Ctrl+C acts promptly; false once a stop was requested.
bool sleepFor(std::chrono::milliseconds ms) {
    const auto deadline = Clock::now() + ms;
    while (Clock::now() < deadline) {
        if (stopRequested) return false;
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
    }
    return !stopRequested;
}

// Sends one lamp command and waits for the reply it promises ("lamp on" -> "lamp_on").
bool sendLamp(PicoLink& pico, const std::string& command, const std::string& token) {
    return pico.send(command) && pico.waitFor(token, kLampReplyTimeout);
}

// --lamp-cont: lamps on until Ctrl+C. --lamp-flash: a short flash every second, which heats
// the lamps and the sample far less while the sample is being positioned. Both check the reply
// to every command, so a Pico link that dies is reported instead of leaving the lamps in an
// unknown state; the firmware's keepalive switches the relay off by itself either way.
int runLampMode(LampMode mode) {
    PicoLink pico;
    if (!pico.open()) {
        std::cerr << "[ERROR] No Pico on " << picoSerialPort() << ".\n";
        return 7;
    }
    std::signal(SIGINT, requestStop);
    std::signal(SIGTERM, requestStop);
    std::signal(SIGHUP, requestStop);

    if (!sendLamp(pico, "lamp on", "lamp_on")) {
        std::cerr << "[ERROR] The Pico did not confirm 'lamp on' (got: \"" << pico.received()
                  << "\"). Its firmware may predate --lamp-cont: upload "
                     "acquisition/pico_firmware/main.py.\n";
        (void)pico.send("lamp off");
        return 7;
    }
    const auto start = Clock::now();
    auto lastConfirmed = start;
    bool lampsOn = true;  // the last relay state the Pico confirmed
    int flashes = 1;      // the "lamp on" above
    std::cout << (mode == LampMode::Flash
                      ? "[INFO] Flashing the lamps at 1 Hz. Press Ctrl+C to stop."
                      : "[INFO] Lamps ON. Press Ctrl+C to switch them off.")
              << std::endl;

    int exitCode = 0;
    while (true) {
        if (Clock::now() - start >= std::chrono::seconds(kMaxOnStretchSec)) {
            std::cout << "\n[INFO] " << kMaxOnStretchSec / 60
                      << " min limit for continuous light reached." << std::endl;
            break;
        }
        if (mode == LampMode::Flash) {
            if (!sleepFor(kFlashOn)) break;
            if (!sendLamp(pico, "lamp off", "lamp_off")) {
                std::cerr << "\n[ERROR] The Pico did not confirm 'lamp off'.\n";
                exitCode = 7;
                break;
            }
            lampsOn = false;
            if (!sleepFor(kFlashPeriod - kFlashOn)) break;
            if (!sendLamp(pico, "lamp on", "lamp_on")) {
                std::cerr << "\n[ERROR] The Pico did not confirm 'lamp on'.\n";
                exitCode = 7;
                break;
            }
            lastConfirmed = Clock::now();
            lampsOn = true;
            std::cout << "\r[INFO] Flash " << ++flashes << "        " << std::flush;
        } else {
            if (!sleepFor(kLampKeepalive)) break;
            if (sendLamp(pico, "lamp on", "lamp_on")) {
                lastConfirmed = Clock::now();
            } else if (Clock::now() - lastConfirmed > kPicoLostAfter) {
                std::cerr << "\n[ERROR] The Pico stopped answering; it has switched the lamps off.\n";
                exitCode = 7;
                break;
            }
            const auto onSec =
                std::chrono::duration_cast<std::chrono::seconds>(Clock::now() - start).count();
            std::cout << "\r[INFO] Lamps on for " << onSec / 60 << ":" << std::setw(2)
                      << std::setfill('0') << onSec % 60 << std::setfill(' ') << std::flush;
        }
    }

    // Ctrl+C during a flash's on phase leaves the relay on, so this switches it off too.
    if (lampsOn) {
        if (sendLamp(pico, "lamp off", "lamp_off")) {
            std::cout << "\n[INFO] Lamps OFF." << std::endl;
        } else {
            std::cerr << "\n[WARN] No confirmation of 'lamp off'; the Pico switches the lamps off "
                         "within 3 s anyway. Check them.\n";
            if (exitCode == 0) exitCode = 7;
        }
    } else {
        std::cout << "\n[INFO] Stopped after " << flashes << " flashes; the lamps are off."
                  << std::endl;
    }
    return exitCode;
}


// Requested lamp schedule: the continuous pulse from the positional arguments, or the
// --illum pattern. The host sends one command and the Pico runs the pattern, so this is
// also what labels each frame in frames.csv.
struct LampSchedule {
    bool pattern = false;
    long long onMs = 0;   // continuous: whole seconds (the Pico's ping takes seconds)
    long long offMs = 0;
    int cycles = 1;
    std::string text = "continuous";

    long long onTimeMs() const { return pattern ? onMs * cycles : onMs; }
    // Longest continuous on-time: off phases shorter than kMinBreakSec don't break it.
    long long longestStretchMs() const {
        if (!pattern || offMs >= kMinBreakSec * 1000LL) return onMs;
        return onMs * cycles + offMs * (cycles - 1);
    }
    long long totalMs() const { return pattern ? (onMs + offMs) * cycles : onMs; }
    double onTimeSec() const { return onTimeMs() / 1000.0; }
    double longestStretchSec() const { return longestStretchMs() / 1000.0; }
    double totalSec() const { return totalMs() / 1000.0; }

    std::string command(int frameIndex) const {
        if (!pattern) {
            const long long sec = onMs / 1000;
            return "ping " + std::to_string(frameIndex) + " " + std::to_string(sec) + " " +
                   std::to_string(sec);
        }
        return "pattern " + std::to_string(onMs) + " " + std::to_string(offMs) + " " +
               std::to_string(cycles);
    }

    // Requested relay state `seconds` after the command was sent.
    bool onAt(double seconds) const {
        if (seconds < 0.0) return false;
        const double on = onMs / 1000.0;
        if (!pattern) return seconds < on;
        const double cycle = (onMs + offMs) / 1000.0;
        if (seconds >= cycle * cycles) return false;
        return std::fmod(seconds, cycle) < on;
    }
};

// --illum cont:SEC | square:PERIOD_S:DUTY_%:TOTAL_S | train:ON_S:OFF_S:COUNT
bool parseIllum(const std::string& spec, LampSchedule& schedule) {
    std::vector<std::string> parts;
    size_t pos = 0;
    while (true) {
        const size_t comma = spec.find(':', pos);
        parts.push_back(spec.substr(pos, comma == std::string::npos ? std::string::npos : comma - pos));
        if (comma == std::string::npos) break;
        pos = comma + 1;
    }
    // Pattern times are seconds with decimals (millisecond resolution); each phase must
    // last at least kMinPhaseMs, which the relay and the lamp filaments can follow.
    int a = 0, c = 0;
    double x = 0.0, y = 0.0, z = 0.0;
    if (parts.size() == 2 && (parts[0] == "cont" || parts[0] == "pulse")) {
        if (!parseInt(parts[1], a) || a <= 0) return false;   // the Pico's ping takes seconds
        schedule = LampSchedule{};
        schedule.onMs = a * 1000LL;
        schedule.text = spec;
        return true;
    }
    if (parts.size() == 4 && parts[0] == "square") {
        if (!parseDouble(parts[1], x) || !parseDouble(parts[2], y) || !parseDouble(parts[3], z)) return false;
        if (x <= 0.0 || y < 10.0 || y > 90.0 || z < x) return false;
        const long long periodMs = std::llround(x * 1000.0);
        schedule = LampSchedule{};
        schedule.pattern = true;
        schedule.onMs = std::llround(x * 1000.0 * y / 100.0);
        schedule.offMs = periodMs - schedule.onMs;
        schedule.cycles = static_cast<int>(std::floor(z / x + 1e-9));
        schedule.text = spec;
        return schedule.onMs >= kMinPhaseMs && schedule.offMs >= kMinPhaseMs;
    }
    if (parts.size() == 4 && parts[0] == "train") {
        if (!parseDouble(parts[1], x) || !parseDouble(parts[2], y) || !parseInt(parts[3], c)) return false;
        if (c < 1) return false;
        schedule = LampSchedule{};
        schedule.pattern = true;
        schedule.onMs = std::llround(x * 1000.0);
        schedule.offMs = std::llround(y * 1000.0);
        schedule.cycles = c;
        schedule.text = spec;
        return schedule.onMs >= kMinPhaseMs && (schedule.offMs >= kMinPhaseMs || (schedule.offMs == 0 && c == 1));
    }
    return false;
}

// --probe: the sample's brightness in calibrated DN (the counts a recording saves), for
// the checks between heats. No session folder; camera setup exactly as for a recording,
// including its startup flat-field correction (~5 s with the shutter closed). The level
// shifts with every flat-field (by 161 DN once, scene unchanged), so a probe without one
// would compare a different correction with the recording's baseline.
int runProbe(const Options& opt) {
    wic::LicenseFile license(opt.licensePath.c_str());
    if (!license.isOk()) {
        std::cerr << "[ERROR] Could not load license file " << opt.licensePath << "\n";
        return 2;
    }
    wic::WIC* wic = wic::findAndConnect(license);
    if (!wic || !wic->connected()) {
        std::cerr << "[ERROR] Could not connect to WIC " << license.serialNumber() << "\n";
        return 2;
    }
    if (wic->doDefaultWICSettings().status != wic::ResponseStatus::Ok) {
        std::cerr << "[ERROR] Failed to apply default settings.\n";
        return 4;
    }
    const wic::Range range = (opt.rangeName == "high") ? wic::Range::High : wic::Range::Low;
    if (!wic->setRangeAndLens(range, kLens).isOk()) {
        std::cerr << "[ERROR] Failed to set range " << opt.rangeName << " / lens " << kLens << "\n";
        return 4;
    }
    if (!wic->setNUCUpdateMode(wic::NUCUpdateModes::Manual).isOk()) {
        std::cerr << "[ERROR] Failed to set manual NUC mode.\n";
        return 4;
    }
    if (wic->setIntegratedNUCUpdateFrames(wic::IntegratedNUCUpdateFrames::Frames16) !=
        wic::ResponseStatus::Ok) {
        std::cerr << "[ERROR] Failed to set integrated NUC frames.\n";
        return 4;
    }
    double ffcAnchorC = NAN;
    if (!runFlatField(wic, ffcAnchorC)) {
        return 4;
    }
    auto resolution = wic->getResolution();
    const int width = resolution.result[0];
    const int height = resolution.result[1];
    if (!resolution.isOk() || width <= 0 || height <= 0) {
        std::cerr << "[ERROR] Invalid resolution.\n";
        return 3;
    }
    int r0 = opt.probeRoi[0], r1 = opt.probeRoi[1], c0 = opt.probeRoi[2], c1 = opt.probeRoi[3];
    if (r0 < 0) r0 = 0;
    if (c0 < 0) c0 = 0;
    if (r1 <= r0 || r1 > height) r1 = height;
    if (c1 <= c0 || c1 > width) c1 = width;

    auto sensorRead = wic->getCameraTemperature(wic::CameraTemperature::SensorTemp);
    if (!sensorRead.isOk()) {
        std::cerr << "[ERROR] Could not read the sensor temperature the calibration needs.\n";
        return 4;
    }
    double sensorTempC = sensorRead.result;

    auto grabber = wic->frameGrabber();
    grabber->setup();
    std::vector<uint16_t> buffer(static_cast<size_t>(width) * height);
    std::vector<uint16_t> values;
    values.reserve(static_cast<size_t>(r1 - r0) * (c1 - c0));
    std::vector<double> means;
    const auto start = Clock::now();

    for (int frame = 0; frame < opt.probeFrames; ++frame) {
        wic::FrameGrabberError error;
        grabber->getBuffer(reinterpret_cast<uint8_t*>(buffer.data()), error, 1000);
        if (error != wic::FrameGrabberError::None) {
            std::cerr << "[ERROR] Frame grabber error at probe frame " << frame << "\n";
            return 6;
        }
        if (frame % kSensorTempRefreshFrames == 0) {
            auto s = wic->getCameraTemperature(wic::CameraTemperature::SensorTemp);
            if (s.isOk()) sensorTempC = s.result;
        }
        wic->calibrateRawInplace(buffer.data(), buffer.size(), sensorTempC);
        values.clear();
        double sum = 0.0;
        uint16_t lo = 65535, hi = 0;
        for (int y = r0; y < r1; ++y) {
            for (int x = c0; x < c1; ++x) {
                const uint16_t v = buffer[static_cast<size_t>(y) * width + x];
                sum += v;
                values.push_back(v);
                if (v < lo) lo = v;
                if (v > hi) hi = v;
            }
        }
        const size_t n = values.size();
        std::nth_element(values.begin(), values.begin() + n / 2, values.end());
        const double mean = sum / static_cast<double>(n);
        means.push_back(mean);
        const double elapsed = std::chrono::duration<double>(Clock::now() - start).count();
        std::cout << "PROBE " << frame << " t=" << std::fixed << std::setprecision(2) << elapsed
                  << " mean=" << std::setprecision(1) << mean << " median=" << values[n / 2]
                  << " min=" << lo << " max=" << hi << std::endl;
    }

    const size_t n = means.size();
    const size_t half = n / 2;
    double firstHalf = 0.0, lastHalf = 0.0, meanOfMeans = 0.0;
    for (size_t i = 0; i < half; ++i) firstHalf += means[i];
    for (size_t i = half; i < n; ++i) lastHalf += means[i];
    for (double m : means) meanOfMeans += m;
    firstHalf /= static_cast<double>(half ? half : 1);
    lastHalf /= static_cast<double>(n - half ? n - half : 1);
    meanOfMeans /= static_cast<double>(n ? n : 1);
    std::cout << "PROBE_SUMMARY frames=" << n << " roi=" << r0 << "," << r1 << "," << c0 << "," << c1
              << " mean=" << std::fixed << std::setprecision(1) << meanOfMeans
              << " drift_dn=" << std::setprecision(2) << (lastHalf - firstHalf)
              << " ffc_reference_temp_c=" << std::setprecision(2) << ffcAnchorC << std::endl;

    if (!opt.probeDump.empty()) {
        const size_t bytes = static_cast<size_t>(width) * height * sizeof(uint16_t);
        if (!writeBinary(fs::path(opt.probeDump), buffer.data(), bytes)) {
            std::cerr << "[ERROR] Could not write " << opt.probeDump << "\n";
            return 8;
        }
        std::cout << "[INFO] Last probe frame written to " << opt.probeDump << "\n";
    }
    return 0;
}
}  // namespace

int main(int argc, char* argv[]) {
    Options opt;
    if (!parseArgs(argc, argv, opt)) {
        printUsage(argv[0]);
        return 1;
    }
    if (opt.lampMode != LampMode::Off) return runLampMode(opt.lampMode);
    if (opt.probe) return runProbe(opt);

    // Lamp schedule: the continuous pulse from the positional arguments, or --illum.
    LampSchedule schedule;
    if (!opt.illumSpec.empty()) {
        if (opt.heatingDurationSec > 0) {
            std::cerr << "[ERROR] --illum replaces heating_duration_sec; pass 0 there\n";
            return 1;
        }
        if (!parseIllum(opt.illumSpec, schedule)) {
            std::cerr << "[ERROR] Bad --illum \"" << opt.illumSpec << "\": use cont:SEC, "
                         "square:PERIOD_S:DUTY_%:TOTAL_S or train:ON_S:OFF_S:COUNT\n";
            return 1;
        }
        if (schedule.longestStretchMs() > kMaxOnStretchSec * 1000LL) {
            std::cerr << "[ERROR] --illum " << schedule.text << " keeps the lamps on for "
                      << schedule.longestStretchSec() << " s at a stretch (breaks under "
                      << kMinBreakSec << " s don't count); the limit is " << kMaxOnStretchSec
                      << " s (MAX_ON_STRETCH_SEC)\n";
            return 1;
        }
        if (schedule.onTimeMs() > kMaxHeatingSec * 1000LL) {
            std::cerr << "[ERROR] --illum " << schedule.text << " lights the lamps for "
                      << schedule.onTimeSec() << " s in total; the Pico caps one command at "
                      << kMaxHeatingSec << " s (MAX_HEATING_SEC)\n";
            return 1;
        }
        if (schedule.totalMs() > kMaxPatternSpanSec * 1000LL) {
            std::cerr << "[ERROR] --illum " << schedule.text << " spans " << schedule.totalSec()
                      << " s; the Pico caps a pattern at " << kMaxPatternSpanSec
                      << " s (MAX_PATTERN_SPAN_SEC)\n";
            return 1;
        }
    } else {
        schedule.onMs = opt.heatingDurationSec * 1000LL;
    }
    const bool heatingRequested =
        schedule.onTimeMs() > 0 && opt.heatingStartFrame < opt.frameCount;
    const int fastFrames = opt.fastFrames > 0 ? opt.fastFrames : opt.frameCount;

    // --- Output folder (never overwrite a previous session) ---
    const fs::path rootDir = fs::path(opt.dataDir) / opt.sessionName;
    if (fs::exists(rootDir) && !fs::is_empty(rootDir)) {
        std::cerr << "[ERROR] " << rootDir << " already exists; choose another session name.\n";
        return 5;
    }

    // --- Pico link, opened first: if heating was requested but the Pico can't be
    // reached, stop now instead of recording a session without heating ---
    PicoLink pico;
    Heating heating = Heating::NotRequested;
    if (heatingRequested) {
        if (!pico.open()) {
            std::cerr << "[ERROR] No Pico on " << picoSerialPort()
                      << "; nothing recorded. Use heating_duration_sec = 0 to record without "
                         "heating.\n";
            return 7;
        }
        heating = Heating::Waiting;
        std::cout << "[INFO] Pico link open on " << picoSerialPort() << "\n";
    }

    // --- Connect with the license, so calibrateRawInplace actually calibrates ---
    wic::LicenseFile license(opt.licensePath.c_str());
    if (!license.isOk()) {
        std::cerr << "[ERROR] Could not load license file " << opt.licensePath << "\n";
        return 2;
    }
    wic::WIC* wic = wic::findAndConnect(license);
    if (!wic || !wic->connected()) {
        std::cerr << "[ERROR] Could not connect to WIC " << license.serialNumber() << ".\n";
        return 2;
    }
    std::cout << "[INFO] Connected to WIC " << license.serialNumber() << "\n";

    if (wic->doDefaultWICSettings().status != wic::ResponseStatus::Ok) {
        std::cerr << "[ERROR] Failed to apply default settings.\n";
        return 4;
    }

    // Range and lens decide which calibration is applied. Set the range once, here,
    // and never switch it mid-session.
    const wic::Range range = (opt.rangeName == "high") ? wic::Range::High : wic::Range::Low;
    auto rangeRes = wic->setRangeAndLens(range, kLens);
    if (!rangeRes.isOk()) {
        std::cerr << "[ERROR] Failed to set range " << opt.rangeName << " / lens " << kLens << ": "
                  << wic::responseStatusToStr(rangeRes.status) << "\n";
        return 4;
    }
    if (rangeRes.result > 0) {
        std::cerr << "[WARN] " << rangeRes.result
                  << " errors in the camera's correction data; check frames for artifacts\n";
    }
    const auto tempRes = wic->getCurrentTemperatureResolution();  // must follow setRangeAndLens

    auto resolution = wic->getResolution();
    const int width = resolution.result[0];
    const int height = resolution.result[1];
    if (!resolution.isOk() || width <= 0 || height <= 0) {
        std::cerr << "[ERROR] Invalid resolution.\n";
        return 3;
    }

    // --- NUC: manual mode keeps the shutter open for the whole recording ---
    const auto nucMode =
        (opt.nucMode == "auto") ? wic::NUCUpdateModes::Auto : wic::NUCUpdateModes::Manual;
    if (!wic->setNUCUpdateMode(nucMode).isOk()) {
        std::cerr << "[ERROR] Failed to set NUC mode " << opt.nucMode << ".\n";
        return 4;
    }
    if (wic->setIntegratedNUCUpdateFrames(wic::IntegratedNUCUpdateFrames::Frames16) !=
        wic::ResponseStatus::Ok) {
        std::cerr << "[ERROR] Failed to set integrated NUC frames.\n";
        return 4;
    }
    double ffcAnchorC = NAN;
    if (!runFlatField(wic, ffcAnchorC)) {
        return 4;
    }

    auto sensorRead = wic->getCameraTemperature(wic::CameraTemperature::SensorTemp);
    double sensorTempC = sensorRead.isOk() ? sensorRead.result : 0.0;
    if (!sensorRead.isOk()) {
        std::cerr << "[WARN] Could not read sensor temperature; calibrating with 0 C until it "
                     "can be read\n";
    }

    // --- Create the session folder and its metadata ---
    if (opt.saveRaw) fs::create_directories(rootDir / "raw");
    if (opt.saveCalibrated) fs::create_directories(rootDir / "calibrated");
    if (opt.saveTemperature) fs::create_directories(rootDir / "temperature");
    std::string savedOutputs;
    for (const auto& [on, name] : {std::pair{opt.saveCalibrated, "calibrated"},
                                   std::pair{opt.saveRaw, "raw"},
                                   std::pair{opt.saveTemperature, "temperature"}}) {
        if (on) savedOutputs += (savedOutputs.empty() ? "" : ",") + std::string(name);
    }

    std::ofstream sessionTxt(rootDir / "session.txt");
    sessionTxt << "started: " << localTimestamp() << "\n"
               << "command:";
    for (int i = 0; i < argc; ++i) sessionTxt << " " << argv[i];
    sessionTxt << "\n"
               << "camera_serial: " << license.serialNumber() << "\n"
               << "license: " << opt.licensePath << "\n"
               << "lens: " << kLens << "\n"
               << "range: " << opt.rangeName << "\n"
               << "nuc_mode: " << opt.nucMode << "\n"
               << "ffc_reference_temp_c: " << ffcAnchorC << "\n"
               << "resolution: " << width << "x" << height << "\n"
               << "camera_fps: " << wic->getSpeed() << "\n"
               << "frame_count: " << opt.frameCount << "\n"
               << "heating_start_frame: " << opt.heatingStartFrame << "\n"
               << "heating_duration_sec: " << opt.heatingDurationSec << "\n"
               << "illum: " << schedule.text << "\n"
               << "lamp_on_time_sec: " << schedule.onTimeSec() << "\n"
               << "fast_frames: " << fastFrames << "\n"
               << "every_n: " << opt.everyN << "\n"
               << "saved: " << savedOutputs << "\n";
    sessionTxt.flush();

    std::ofstream framesCsv(rootDir / "frames.csv");
    // lamp_on is the requested relay state of the schedule at that frame
    framesCsv << "frame,time_s,sensor_temp_c,lamp_on\n";

    Clock::time_point heatingSentAt{};
    int lampOnFrame = -1, lampOffFrame = -1;

    // --- Capture ---
    auto grabber = wic->frameGrabber();
    grabber->setup();
    std::vector<uint16_t> buffer(static_cast<size_t>(width) * height);
    std::vector<float> temperatures(buffer.size());
    const size_t frameBytes = buffer.size() * sizeof(uint16_t);

    Clock::time_point t0{};
    double lastTimeS = 0.0;
    int grabs = 0;      // frames taken from the camera
    int saved = 0;      // frames written to disk (--every drops the rest)
    int exitCode = 0;

    for (int frame = 0; frame < opt.frameCount; ++frame) {
        wic::FrameGrabberError error;
        grabber->getBuffer(reinterpret_cast<uint8_t*>(buffer.data()), error, 1000);
        const auto now = Clock::now();
        if (error != wic::FrameGrabberError::None) {
            std::cerr << "[ERROR] Frame grabber error at frame " << frame << ".\n";
            exitCode = 6;
            break;
        }
        ++grabs;
        if (frame == 0) t0 = now;
        lastTimeS = std::chrono::duration<double>(now - t0).count();

        // Heating status as of this frame (accurate to about one frame period).
        if (heating == Heating::On) {
            switch (pico.poll()) {
                case PicoLink::Reply::Pong:
                    heating = Heating::Done;
                    lampOffFrame = frame;
                    std::cout << "[INFO] Heating finished at frame " << frame << ".\n";
                    break;
                case PicoLink::Reply::Error:
                    heating = Heating::Failed;
                    std::cerr << "[ERROR] Pico rejected the heating command: " << pico.received()
                              << "\n";
                    break;
                case PicoLink::Reply::Pending:
                    if (now - heatingSentAt >
                        std::chrono::milliseconds(schedule.totalMs() + kPongGraceSec * 1000LL)) {
                        heating = Heating::Failed;
                        std::cerr << "[ERROR] No pong from the Pico " << schedule.totalSec() +
                                         kPongGraceSec
                                  << " s after the heating command. Got: " << pico.received()
                                  << "\n";
                    }
                    break;
            }
        }

        if (frame % kSensorTempRefreshFrames == 0) {
            auto s = wic->getCameraTemperature(wic::CameraTemperature::SensorTemp);
            if (s.isOk()) sensorTempC = s.result;
        }

        const int lampOn =
            (heating == Heating::On &&
             schedule.onAt(std::chrono::duration<double>(now - heatingSentAt).count()))
                ? 1
                : 0;
        framesCsv << frame << ',' << std::fixed << std::setprecision(4) << lastTimeS << ','
                  << std::setprecision(2) << sensorTempC << ',' << lampOn << '\n';

        // --every: after --fast frames, keep one of every n-th frame so a long cooling
        // tail costs little disk. Frames are still taken from the camera at full rate.
        const bool saveThis = (frame < fastFrames) || ((frame - fastFrames) % opt.everyN == 0);
        if (saveThis) {
            const std::string name = std::to_string(frame) + ".bin";
            bool ok = true;
            if (opt.saveRaw) ok = writeBinary(rootDir / "raw" / name, buffer.data(), frameBytes);
            wic->calibrateRawInplace(buffer.data(), buffer.size(), sensorTempC);
            if (opt.saveCalibrated) {
                ok = writeBinary(rootDir / "calibrated" / name, buffer.data(), frameBytes) && ok;
            }
            if (opt.saveTemperature) {
                for (size_t i = 0; i < buffer.size(); ++i) {
                    temperatures[i] = static_cast<float>(wic::rawToCelsius(buffer[i], tempRes));
                }
                ok = writeBinary(rootDir / "temperature" / name, temperatures.data(),
                                 temperatures.size() * sizeof(float)) &&
                     ok;
            }
            if (!ok) {
                std::cerr << "[ERROR] Could not write frame " << frame << " (disk full?).\n";
                exitCode = 8;
                break;
            }
            ++saved;
        }

        // Start heating after this frame is stored; frames keep coming while the
        // lamps are on, and the "pong" is picked up by poll() above.
        if (frame == opt.heatingStartFrame && heating == Heating::Waiting) {
            if (pico.send(schedule.command(frame))) {
                heating = Heating::On;
                heatingSentAt = Clock::now();
                lampOnFrame = frame + 1;
                std::cout << "[INFO] Lamps: " << schedule.text << " after frame " << frame
                          << " (on time " << schedule.onTimeSec() << " s, span "
                          << schedule.totalSec() << " s).\n";
            } else {
                heating = Heating::Failed;
            }
        }

        if (frame % kSensorTempRefreshFrames == 0) framesCsv.flush();
        if (opt.frameCount <= 4000 || frame % 300 == 0) {
            std::cout << "[INFO] Frame " << frame << " captured"
                      << (saveThis ? "." : " (not saved).") << "\n";
        }
    }
    framesCsv.close();

    // --- Summary ---
    const double fps = (grabs > 1 && lastTimeS > 0) ? (grabs - 1) / lastTimeS : 0.0;
    std::string heatingResult = "not requested";
    if (heating == Heating::Done) {
        heatingResult = "ok, lamp_on frames " + std::to_string(lampOnFrame) + ".." +
                        std::to_string(lampOffFrame - 1);
    } else if (heating == Heating::On) {
        heatingResult = "still on when recording ended (the Pico switches it off by itself)";
        std::cerr << "[WARN] Recording ended before heating finished.\n";
    } else if (heating == Heating::Waiting) {
        heatingResult = "not started (recording stopped before heating_start_frame)";
    } else if (heating == Heating::Failed) {
        heatingResult = "FAILED";
        if (exitCode == 0) exitCode = 7;
    }

    sessionTxt << "frames_grabbed: " << grabs << "\n"
               << "frames_saved: " << saved << "\n"
               << "frames_captured: " << saved << "\n"
               << "duration_s: " << std::fixed << std::setprecision(3) << lastTimeS << "\n"
               << "measured_fps: " << std::setprecision(2) << fps << "\n"
               << "heating: " << heatingResult << "\n"
               << "finished: " << localTimestamp() << "\n";

    std::cout << "[INFO] Done: " << grabs << " frames taken, " << saved << " saved, in "
              << std::setprecision(1) << lastTimeS << " s (" << std::setprecision(2) << fps
              << " fps). Heating: " << heatingResult << ".\n";
    return exitCode;
}
