#include "../native-rex/src/circle_heading.h"
#include <cassert>
int main(){
 using namespace circle_heading;
 assert(follows(0x392e72bd,0x8500e749));
 assert(follows(0x36212ce1,0x9afeed8f));
 assert(!follows(0x392e72bd,0x9afeed8f));
 assert(!follows(0x36212ce1,0x232a7457));
 assert(!follows(0x392e72bd,0x611ae221));
 assert(!follows(0,0));
}
