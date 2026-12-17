// The board-specific pieces a bare-metal link supplies: the heap newlib's
// libnosys sbrk grows into, bounded by `end` (placed by smoke.sh's link).
extern "C" {
alignas(8) char __heap_start[64 * 1024];
}
