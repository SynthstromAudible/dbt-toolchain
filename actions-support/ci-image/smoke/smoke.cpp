// Toolchain smoke test (see smoke.sh). Everything depends on argc/argv so the
// optimiser cannot fold it away: the link must really resolve libstdc++'s
// algorithms and exception runtime, libgcc's unwinder, and newlib's malloc,
// strlen and libm.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <numeric>
#include <stdexcept>
#include <string_view>
#include <vector>

int main(int argc, char** argv) {
  std::vector<int32_t> v(static_cast<size_t>(argc) * 16);
  std::iota(v.rbegin(), v.rend(), argc);
  std::stable_sort(v.begin(), v.end());
  std::string_view name{argv[0], std::strlen(argv[0])};
  int caught = 0;
  try {
    // .at() past the end throws std::out_of_range through libstdc++'s __throw_out_of_range_fmt.
    caught = v.at(static_cast<size_t>(argc) * 32);
  } catch (const std::out_of_range&) {
    caught = 1;
  }
  return v.front() + static_cast<int>(name.find('/')) + caught +
         static_cast<int>(std::lround(std::sin(static_cast<float>(argc))));
}
