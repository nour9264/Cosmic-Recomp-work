#pragma once
#include <cstdint>
#ifdef _WIN32
#include <Windows.h>
#endif
namespace ben10::vm_guard {
// Issue 31: the bit pattern for 0.5f is also a possible guest address.
// Never discard it based on the value alone. Probe only this rare operand.
inline bool MissingMemberPage(uint32_t value, const void* member) {
#ifdef _WIN32
  if (value != 0x3F000000u) return false;
  MEMORY_BASIC_INFORMATION page{};
  if (!VirtualQuery(member, &page, sizeof(page))) return false;
  return page.State != MEM_COMMIT || (page.Protect & (PAGE_NOACCESS | PAGE_GUARD)) != 0;
#else
  return false;
#endif
}
}