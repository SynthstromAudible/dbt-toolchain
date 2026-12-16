// Toolchain smoke test (see smoke.sh). Everything depends on argc/argv so the
// optimiser cannot fold it away: the link must really resolve libstdc++'s
// algorithms, libsupc++'s operator new/delete, and picolibc's malloc/strlen.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <numeric>
#include <string_view>
#include <vector>

int main(int argc, char** argv) {
  std::vector<int32_t> v(static_cast<size_t>(argc) * 16);
  std::iota(v.rbegin(), v.rend(), argc);
  std::stable_sort(v.begin(), v.end());
  std::string_view name{argv[0], std::strlen(argv[0])};
  return v.front() + static_cast<int>(name.find('/'));
}
