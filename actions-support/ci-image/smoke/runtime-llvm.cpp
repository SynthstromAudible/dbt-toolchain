// The board-specific piece the LLVM link needs beyond runtime.cpp: picolibc's abort() ends in _exit, which
// a bare-metal program supplies. (Its sbrk grows the heap from __heap_start to __heap_end, which the link
// in smoke-llvm.sh places.)
extern "C" [[noreturn]] void _exit(int) {
  for (;;) {
  }
}
