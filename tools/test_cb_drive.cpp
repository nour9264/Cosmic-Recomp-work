#include "../native-rex/src/cb_drive.h"
#include <cassert>
#include <cmath>
int main(){using namespace cb_drive;
 for(int fps:{30,60,120}){
  int hits=0;
  for(int i=0;i<fps;i++)hits+=contact(float(i)/fps,float(i+1)/fps);
  assert(hits==1);
 }
 for(unsigned k:{tri,square}){
  assert(scale(k,5,.25f,0)==0 && scale(k,5,.25f,5.775f)>.99f);
  assert(scale(k,5,.25f,2.8f)<.5f && scale(k,8,.22f,5.775f)==0);
 }
 assert(scale(tri,5,59.f/114,5.775f)==0);
 assert(scale(circle,5,17.f/30,0)==1 && scale(circle,5,19.f/30,0)==0);
 assert(scale(burn,5,.8f,0)==1 && scale(burn,8,.2f,0)==0);
 assert(scale(0x1234,5,.8f,0)==1);
 for(auto e:{square,burn}){
  assert(exit_speed(e,0)==0 && exit_speed(e,1)==0);
  assert(exit_speed(e,.55f)>0 && exit_speed(e,.85f)>exit_speed(e,.55f));
  for(int fps:{30,60,120}){double d=0;for(int i=0;i*30<35*fps;i++)d+=exit_speed(e,float(i*30)/(35*fps))/fps;assert(d>.7 && d<1.6);}
 }
 assert(exit_speed(circle,.85f)==0 && exit_speed(tri,.85f)==0);
 for(int i=0;i<6;i++)assert(pulse(i,(16.f+8*i)/114));
 float a[16]={1,0,0,0,0,1,0,0,0,0,1,0,5,2,7,1};
 float b[16]={0,0,-1,0,0,1,0,0,1,0,0,0,10,1,3,1};
 auto target=world(a,{-2.5f,.035f,1.f});auto after=world(b,local(b,target));
 assert(std::fabs(target.x-after.x)<1e-4 && std::fabs(target.z-after.z)<1e-4 && std::fabs(target.y-after.y)<1e-4);
}
