#pragma once
#include "cb_drive.h"
#include "slot_freeze.h"
#include "orb_hands.h"
namespace cb_drive {
using ben10::slot_freeze::Load;
using ben10::slot_freeze::F;
using ben10::slot_freeze::Ok;
using ben10::orb_hands::StoreF;
inline bool enabled(){static const bool on=[](){const char* v=std::getenv("COSMIC_CB_DRIVE");return v && !std::strcmp(v,"1");}();return on;}
inline float elapsed(const uint8_t* b,uint32_t a){float total=F(b,a+1896),left=F(b,a+1892);return total>0 && left>=0 && left<=total ? 1.f-left/total:-1.f;}
inline void drive(uint8_t* b,uint32_t a,uint32_t rec){
 if(!enabled() || !Ok(rec))return;
 auto e=Load(b,rec+120);if(e!=circle && e!=tri && e!=square && e!=burn)return;
 auto phase=Load(b,a+1928);
 if(phase==3 && (e==square || e==tri)){
  for(auto i:{1932,1936,1940})StoreF(b,a+i,0.f);
  return;
 }
 if(phase!=5 && phase!=8)return;
 const float t=elapsed(b,a);if(t<0 && phase!=8)return;
 if(phase==8 && (e==square || e==burn)){
  const float speed=exit_speed(e,t), fx=F(b,a+176), fz=F(b,a+184);
  const float length=std::sqrt(fx*fx+fz*fz);
  if(length>.001f && std::isfinite(length)){
   StoreF(b,a+1932,speed*fx/length);StoreF(b,a+1936,0.f);StoreF(b,a+1940,speed*fz/length);
   static std::atomic<unsigned> seen{0}; const unsigned bit=e==burn?1u:2u;
   if(speed>1.f && !(seen.fetch_or(bit)&bit))REXLOG_INFO("Drive04 recovery event={:08X} t={} speed={}",e,t,speed);
  }
  return;
 }
 float x=F(b,a+80),z=F(b,a+88),mag=std::sqrt(x*x+z*z);
 const float s=scale(e,phase,t,mag);
 if(s==1 && e!=tri && e!=square)return;
 if((e==tri || e==square) && s>0){
  const float v=F(b,a+1900)*s/mag;
  if(!std::isfinite(v))return;
  StoreF(b,a+1932,x*v);StoreF(b,a+1936,0);StoreF(b,a+1940,z*v);
 }else for(auto i:{1932,1936,1940})StoreF(b,a+i,F(b,a+i)*s);
}
inline bool landing(uint8_t* b,uint32_t a){
 if(!enabled() || Load(b,a+1928)!=5 || Load(b,a+2008))return false;
 auto state=Load(b,a+1972);if(!Ok(state))return false;auto rec=Load(b,state+20);
 if(!Ok(rec) || Load(b,rec+120)!=circle)return false;
 const float t=elapsed(b,a);return t>=0 && contact(t,t+F(b,a+1120)/F(b,a+1896));
}
// Paired circular ground rings and overlap centers. Reproject their origins
// through the inverse rigid root, without changing the pulse clocks or scales.
struct Pins{uint32_t actor=0,root=0;float last=-1;bool locked[6]{};Point anchor[6]{};Point initial[12]{};bool saved[12]{};};
inline void pin(uint8_t* b,uint32_t a,uint32_t root){
 if(!enabled() || !Ok(root) || Load(b,root+8)!=0xfb61a9c2u)return;
 static thread_local Pins p;
 if(p.actor!=a || p.root!=root){p=Pins{};p.actor=a;p.root=root;}
 float t=-1;
 if(Load(b,a+1928)==5 && Load(b,a+12)==19){auto state=Load(b,a+1972);if(Ok(state)){auto rec=Load(b,state+20);if(Ok(rec)&&Load(b,rec+120)==tri)t=elapsed(b,a);}}
 if(t<0 && p.last<0)return;
 float mat[16];for(int j=0;j<16;j++){mat[j]=F(b,root+16+4*j);if(!std::isfinite(mat[j]))return;}
 for(int i:{0,4,8}){float n=0;for(int j=0;j<3;j++)n+=mat[i+j]*mat[i+j];if(std::fabs(n-1)>0.03f)return;}
 constexpr uint32_t ids[]={0x61d53120,0x758ff880,0x0288c816,0x9cec5db5,0xebeb6d23,0x72e23c99,0xb48a66d5,0x1b97d2f3,0xd0cb0156,0xcdce31ee,0x0692e24b,0x800690e5};
 uint32_t nodes[12]={};auto child=Load(b,root+176);
 for(int j=0;j<64 && Ok(child);j++,child=Load(b,child+172)){
  const auto key=Load(b,child+8);for(int i=0;i<12;i++)if(ids[i]==key)nodes[i]=child;
 }
 for(int i=0;i<6;i++){
  if(!nodes[i] || !nodes[i+6])continue;
  for(int j:{i,i+6})if(!p.saved[j]){auto n=nodes[j];p.initial[j]={F(b,n+64),F(b,n+68),F(b,n+72)};p.saved[j]=true;}
  if(t<p.last || !pulse(i,t))p.locked[i]=false;
  if(!p.locked[i] && pulse(i,t)){p.anchor[i]=world(mat,p.initial[i]);p.locked[i]=true;}
  for(int j:{i,i+6}){
   auto pt=p.initial[j];if(p.locked[i]){auto q=local(mat,p.anchor[i]);pt.x=q.x;pt.z=q.z;pt.y=q.y+p.initial[j].y-p.initial[i].y;}
   if(!(std::fabs(pt.x)<100 && std::fabs(pt.z)<100 && std::fabs(pt.y)<100))continue;
   const auto n=nodes[j];StoreF(b,n+64,pt.x);StoreF(b,n+68,pt.y);StoreF(b,n+72,pt.z);
  }
 }
 p.last=t;
}
}
