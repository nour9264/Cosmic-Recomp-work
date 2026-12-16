#pragma once
#include <cstdint>
namespace circle_heading {
constexpr bool follows(uint32_t root, uint32_t event) {
    return (root == 0x392E72BDu && event == 0x8500E749u) ||
           (root == 0x36212CE1u && event == 0x2ED690AAu);
}
}
