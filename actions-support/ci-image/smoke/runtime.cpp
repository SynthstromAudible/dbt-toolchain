// The firmware's side of "only libstdc++ comes from GCC", in miniature.
//
// libstdc++.a is built with exceptions, so its out-of-line code still reaches
// __cxa_throw, std::terminate's catch and the personality routine, and through
// them GCC's libgcc unwinder and newlib's _impure_ptr/__errno -- none of which
// the toolpack ships. Like DelugeFirmware's std_throw_shims.cpp, strong
// definitions of the members that would pull them in keep them out:
//  - functexcept.o: the std::__throw_* helpers;
//  - new_op*.o / del_op*.o: global operator new/delete (nothrow new has a catch);
//  - pure.o: __cxa_pure_virtual/__cxa_deleted_virtual.
// Plus the heap bounds a board linker script would provide picolibc's sbrk.
#include <bits/functexcept.h>
#include <cstddef>
#include <cstdlib>
#include <new>

namespace {
[[noreturn]] void fault() { __builtin_trap(); }
} // namespace

namespace std {
void __throw_bad_alloc() { fault(); }
void __throw_bad_array_new_length() { fault(); }
void __throw_length_error(const char*) { fault(); }
void __throw_bad_exception() { fault(); }
void __throw_bad_cast() { fault(); }
void __throw_bad_typeid() { fault(); }
void __throw_logic_error(const char*) { fault(); }
void __throw_domain_error(const char*) { fault(); }
void __throw_invalid_argument(const char*) { fault(); }
void __throw_out_of_range(const char*) { fault(); }
void __throw_out_of_range_fmt(const char*, ...) { fault(); }
void __throw_runtime_error(const char*) { fault(); }
void __throw_range_error(const char*) { fault(); }
void __throw_overflow_error(const char*) { fault(); }
void __throw_underflow_error(const char*) { fault(); }
void __throw_bad_function_call() { fault(); }
} // namespace std

void* operator new(std::size_t n) {
  if (void* p = std::malloc(n)) return p;
  fault();
}
void* operator new[](std::size_t n) { return operator new(n); }
void* operator new(std::size_t n, const std::nothrow_t&) noexcept { return std::malloc(n); }
void* operator new[](std::size_t n, const std::nothrow_t&) noexcept { return std::malloc(n); }
void operator delete(void* p) noexcept { std::free(p); }
void operator delete[](void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
void operator delete[](void* p, std::size_t) noexcept { std::free(p); }
void operator delete(void* p, const std::nothrow_t&) noexcept { std::free(p); }

extern "C" {
void __cxa_pure_virtual() { fault(); }
void __cxa_deleted_virtual() { fault(); }
// __heap_end is placed by smoke.sh's link (--defsym), as a linker script would.
alignas(8) char __heap_start[64 * 1024];
}
