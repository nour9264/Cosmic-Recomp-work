#pragma once
#include <cmath>
#include <cstdint>
#include <initializer_list>
namespace cb_drive {
constexpr uint32_t tri=0x58ee2d01, square=0xa18d130a, circle=0x536c2df9, burn=0xbb52f086;
inline bool contact(float a,float b){return a<17.f/30 && b>=17.f/30;}
inline bool pulse(int i,float t){return i>=0 && i<6 && t>=(16.f+8*i)/114;}
inline float brake(float t,float a,float b){if(t<=a)return 1; if(t>=b)return 0; float x=(t-a)/(b-a);return 1-x*x*(3-2*x);}
inline float scale(uint32_t event,unsigned phase,float t,float stick){
 if(event!=tri && event!=square && event!=circle && event!=burn)return 1;
 if(phase==8)return 0; // no automatic velocity during the shared exit
 if(phase!=5)return 1;
 if(event==circle)return brake(t,17.f/30,19.f/30);
 if(event==burn)return 1;
 if(!(stick>.32f) || !std::isfinite(stick))return 0;
 const float drive=stick>=5.775f?1.f:(stick-.32f)/(5.775f-.32f);
 return drive*(event==tri?brake(t,56.f/114,59.f/114):brake(t,40.f/44,1));
}
// 35 intervals in the shared recovery; offset reverses around sample 15.
inline float exit_speed(uint32_t event,float t){
 if((event!=square && event!=burn) || !(t>0 && t<1))return 0;
 float frame=t*35.f;
 float speed=(.55f+1.7f*(1.f-brake(frame,15,30)))*(1.f-brake(frame,0,5))*brake(frame,31,35);
 return event==burn?speed*1.1f:speed;
}
struct Point{float x,y,z;};
inline Point world(const float* a,Point p){return {a[12]+p.x*a[0]+p.y*a[4]+p.z*a[8],a[13]+p.x*a[1]+p.y*a[5]+p.z*a[9],a[14]+p.x*a[2]+p.y*a[6]+p.z*a[10]};}
inline Point local(const float* a,Point p){float x=p.x-a[12],y=p.y-a[13],z=p.z-a[14];return {a[0]*x+a[1]*y+a[2]*z,a[4]*x+a[5]*y+a[6]*z,a[8]*x+a[9]*y+a[10]*z};}
}
