// Build with clang-cl /O2 /std:c++20 /EHsc. Windows only.
#include "../native-rex/src/shared_memory_audit.h"
#include <iostream>
#include <string_view>
int main(int argc, char** argv) {
  using namespace ben10_shared_audit;
  const bool expect = argc == 2 && std::string_view(argv[1]) == "cycles";
  totals.output = "NUL";
  constexpr int n = 100000;
  auto begin = Clock::now();
  totals.start = begin;
  for(int i=0; i<n; ++i) {
    Request r(1);
    r.Mark(Allocation); r.Mark(ScanSetup); r.Mark(LockWait);
    r.Mark(PageScan); r.Mark(Finish); r.succeeded = (i != 0);
  }
  auto elapsed = std::chrono::duration<double,std::milli>(Clock::now()-begin).count();
  std::cout << "ms=" << elapsed << " validate_ms=" << totals.phase_ms[ValidateMerge] << " samples=" << totals.cycle_samples << '\n';
  if (totals.requests!=n || totals.ranges!=n || totals.failed!=1 || totals.request_ms<=0) return 2;
  if (expect ? !totals.cycle_samples : totals.cycle_samples!=0) return 3;
  totals.output.clear();
  {Request disabled(2); if(disabled.enabled) return 4;}
  return totals.requests==n ? 0 : 5;
}
