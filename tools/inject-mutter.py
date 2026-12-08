#!/usr/bin/env python3

from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
expected = "63d35f702ee9e362e43263742981836ec0710384"

revision = subprocess.check_output(
    ["git", "-C", str(root), "rev-parse", "HEAD"],
    text=True,
).strip()

if revision != expected:
    raise SystemExit("Unsupported Sunshine revision")

changes = {}


def replace(path, old, new):
    if path not in changes:
        changes[path] = (root / path).read_text()

    text = changes[path]

    if text.count(old) != 1:
        raise SystemExit(
            f"Unexpected source anchor: {path}: {old}"
        )

    changes[path] = text.replace(old, new, 1)


# Build option.

replace(
    "cmake/prep/options.cmake",
    "    option(SUNSHINE_ENABLE_PORTAL",
    '''    option(SUNSHINE_ENABLE_MUTTER
            "Enable experimental native Mutter capture" OFF)
    option(SUNSHINE_ENABLE_PORTAL''',
)

cmake = "cmake/compile_definitions/linux.cmake"

replace(
    cmake,
    "if(${SUNSHINE_ENABLE_KWIN} OR ${SUNSHINE_ENABLE_PORTAL})",
    "if(SUNSHINE_ENABLE_KWIN OR SUNSHINE_ENABLE_PORTAL OR SUNSHINE_ENABLE_MUTTER)",
)

replace(
    cmake,
    "# XDG portal\n",
    '''# Experimental native Mutter capture
if(SUNSHINE_ENABLE_MUTTER)
    if(NOT PIPEWIRE_FOUND OR NOT WAYLAND_FOUND)
        message(FATAL_ERROR "Mutter capture requires PipeWire and Wayland")
    endif()

    add_compile_definitions(SUNSHINE_BUILD_MUTTER)
    list(APPEND PLATFORM_TARGET_FILES
            "${CMAKE_SOURCE_DIR}/src/platform/linux/muttergrab.cpp")
endif()

# XDG portal
''',
)

# Strict PipeWire target selection.

pw = "src/platform/linux/pipewire.cpp"

replace(
    pw,
    "    bool negotiate_maxframerate_ = true;",
    '''    bool strict_target_ = false;
    bool negotiate_maxframerate_ = true;''',
)

replace(
    pw,
    "    void set_negotiate_maxframerate",
    '''    void set_strict_target(bool enabled) {
      strict_target_ = enabled;
    }

    void set_negotiate_maxframerate''',
)

replace(
    pw,
    '        BOOST_LOG(debug) << "[pipewire] Create PW stream"sv;',
    '''        if (strict_target_) {
          if (!SUNSHINE_USE_PIPEWIRE_OBJECT_SERIAL ||
              (object_serial & SPA_ID_INVALID) == SPA_ID_INVALID) {
            pw_properties_free(props);
            pw_thread_loop_unlock(loop);
            return -1;
          }

          pw_properties_setf(
            props, PW_KEY_TARGET_OBJECT, "%" PRIu64, object_serial
          );
          pw_properties_set(props, "node.dont-fallback", "true");
          pw_properties_set(props, "node.dont-reconnect", "true");
          pw_properties_set(props, "node.dont-move", "true");
        }

        BOOST_LOG(debug) << "[pipewire] Create PW stream"sv;''',
)

replace(
    pw,
    "        // Connection via legacy (and deprecated) pipewire node id",
    '''        if (strict_target_ && result < 0) {
          pw_thread_loop_unlock(loop);
          return result;
        }

        // Connection via legacy (and deprecated) pipewire node id''',
)

# Register the new capture backend.

misc = "src/platform/linux/misc.cpp"

replace(
    misc,
    "      MAX_FLAGS  ///< The maximum number of flags",
    '''#ifdef SUNSHINE_BUILD_MUTTER
      MUTTER,
#endif
      MAX_FLAGS  ///< The maximum number of flags''',
)

replace(
    misc,
    "#ifdef SUNSHINE_BUILD_PORTAL\n  std::vector<std::string> portal_display_names();",
    '''#ifdef SUNSHINE_BUILD_MUTTER
  std::vector<std::string> mutter_display_names();
  std::shared_ptr<display_t> mutter_display(
    mem_type_e hwdevice_type,
    const std::string &display_name,
    const video::config_t &config
  );
#endif

#ifdef SUNSHINE_BUILD_PORTAL
  std::vector<std::string> portal_display_names();''',
)

replace(
    misc,
    "      return portal_display_names();\n    }\n#endif",
    '''      return portal_display_names();
    }
#endif
#ifdef SUNSHINE_BUILD_MUTTER
    if (sources[source::MUTTER]) {
      return mutter_display_names();
    }
#endif''',
)

replace(
    misc,
    "      return portal_display(hwdevice_type, display_name, config);\n    }\n#endif",
    '''      return portal_display(hwdevice_type, display_name, config);
    }
#endif
#ifdef SUNSHINE_BUILD_MUTTER
    if (sources[source::MUTTER]) {
      return mutter_display(hwdevice_type, display_name, config);
    }
#endif''',
)

replace(
    misc,
    "    if (sources.none()) {\n      BOOST_LOG(error) << \"Unable to initialize capture method\"sv;",
    '''#ifdef SUNSHINE_BUILD_MUTTER
    if (config::video.capture == "mutter" &&
        !mutter_display_names().empty()) {
      sources[source::MUTTER] = true;
    }
#endif

    if (sources.none()) {
      BOOST_LOG(error) << "Unable to initialize capture method"sv;''',
)

# Independent native Mutter adapter.

adapter = "src/platform/linux/muttergrab.cpp"

if (root / adapter).exists():
    raise SystemExit("Mutter adapter already exists")

changes[adapter] = r'''#include <charconv>
#include <cstdlib>
#include <string_view>

#include "pipewire.cpp"

namespace mutter_capture {

  constexpr char display_id[] = "MutterVirtualTest";

  static std::optional<uint64_t> authorized_serial() {
    const char *value =
      std::getenv("SUNSHINE_MUTTER_TEST_SERIAL");

    if (!value) {
      return std::nullopt;
    }

    const std::string_view input(value);
    uint64_t serial = 0;

    auto result = std::from_chars(
      input.data(),
      input.data() + input.size(),
      serial
    );

    if (result.ec != std::errc {} ||
        result.ptr != input.data() + input.size() ||
        serial == 0 ||
        (serial & SPA_ID_INVALID) == SPA_ID_INVALID) {
      return std::nullopt;
    }

    return serial;
  }

  class display_t : public pipewire::pipewire_display_t {
  public:
    int configure_stream(
      const std::string &name,
      int &fd,
      uint32_t &node,
      uint64_t &serial
    ) override {
      const auto target = authorized_serial();

      if (!target || name != display_id) {
        return -1;
      }

      fd = -1;
      node = PW_ID_ANY;
      serial = *target;

      pipewire.set_strict_target(true);

      width = 1280;
      height = 720;
      offset_x = 0;
      offset_y = 0;

      BOOST_LOG(info)
        << "[muttergrab] Explicit virtual capture target: "
        << serial;

      return 0;
    }

    // Temporary geometry for local encoder validation.
    // Not yet intended for remote absolute input.
    void verify_and_update_display_parameters() override {
      logical_width = width;
      logical_height = height;
      env_width = width;
      env_height = height;
      env_logical_width = width;
      env_logical_height = height;
    }

    bool check_stream_dead(
      platf::capture_e &status
    ) override {
      BOOST_LOG(warning)
        << "[muttergrab] Virtual capture stream ended";

      status = platf::capture_e::error;
      return true;
    }

    bool initialize(
      platf::mem_type_e type,
      const std::string &name,
      const video::config_t &config
    ) {
      if (init(type, name, config) != 0) {
        return false;
      }

      return shared_state &&
        shared_state->negotiated_width.load() == 1280 &&
        shared_state->negotiated_height.load() == 720;
    }
  };
}

namespace platf {

  std::vector<std::string> mutter_display_names() {
    if (!mutter_capture::authorized_serial()) {
      return {};
    }

    return {mutter_capture::display_id};
  }

  std::shared_ptr<display_t> mutter_display(
    mem_type_e type,
    const std::string &name,
    const video::config_t &config
  ) {
    if (!pipewire::pipewire_display_t::
          init_pipewire_and_check_hwdevice_type(type)) {
      return nullptr;
    }

    auto display =
      std::make_shared<mutter_capture::display_t>();

    if (!display->initialize(type, name, config)) {
      return nullptr;
    }

    return display;
  }
}
'''

# Write only after all source anchors have been validated.

for path, content in changes.items():
    (root / path).write_text(content)
    print(f"Updated: {path}")

print("PASS: Experimental Mutter backend installed")
