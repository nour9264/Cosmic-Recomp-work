// Windows regression: an inaccessible guest member word must not be read.
#include <Windows.h>
#include <cstdint>
#include "../native-rex/src/vm_member_page.h"
int main() {
  using ben10::vm_guard::MissingMemberPage;
  auto* p = static_cast<unsigned char*>(VirtualAlloc(nullptr,4096,MEM_RESERVE,PAGE_NOACCESS));
  if (!p) return 1;
  if (!MissingMemberPage(0x3f000000u, p+8)) return 2;
  if (!VirtualAlloc(p,4096,MEM_COMMIT,PAGE_READWRITE)) return 3;
  if (MissingMemberPage(0x3f000000u,p+8)) return 4;
  DWORD old;
  if (!VirtualProtect(p,4096,PAGE_NOACCESS,&old)) return 5;
  if (!MissingMemberPage(0x3f000000u,p+8)) return 6;
  if (MissingMemberPage(0x3f000004u,p+8)) return 7;
  return VirtualFree(p,0,MEM_RELEASE) ? 0 : 8;
}
