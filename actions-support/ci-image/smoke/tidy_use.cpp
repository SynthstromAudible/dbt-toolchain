// Imports tidy_mod through the BMI ATfE's clang built; the literal 0 trips
// modernize-use-nullptr, so the check runs past the import.
import tidy_mod;

int *tidy_use(int *p) { return tidy_answer() == 42 ? p : 0; }
