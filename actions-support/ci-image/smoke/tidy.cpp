// clang-tidy smoke input: <arm_neon.h> comes from ATfE's builtin headers
// (clang-tidy's resource dir, beside it in atfe/bin), <vector> from GCC's
// libstdc++ (the compile flags), and the literal 0 trips modernize-use-nullptr.
#include <arm_neon.h>
#include <vector>

int *tidy_smoke(std::vector<int> &v, float32x4_t *q) {
  *q = vdupq_n_f32(1.0f);
  return v.empty() ? 0 : v.data();
}
