// A module for clang-tidy's smoke test: ATfE's clang precompiles it into a BMI,
// which clang-tidy then reads. A clang-tidy built from other sources than the
// compiler misreads the BMI (its language options differ); one built without
// zlib rejects the compressed source buffers in it.
export module tidy_mod;

export int tidy_answer() { return 42; }
