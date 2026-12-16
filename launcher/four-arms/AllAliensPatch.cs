using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;

namespace CosmicRecompi {
    // Source for the authored program: tools/prepare_all_aliens_candidate.py.
    // Original instructions are read only from hash-verified user files.
    internal static partial class AllAliensPatch {
        static uint Read(byte[] b,int p) {
            if(p<0 || p>b.Length-4)throw new InvalidDataException("Truncated All Aliens script.");
            return ((uint)b[p]<<24)|((uint)b[p+1]<<16)|((uint)b[p+2]<<8)|b[p+3];
        }
        static uint Crc(string name) {
            uint c=0xffffffff;
            foreach(byte b in Encoding.ASCII.GetBytes(name.ToLowerInvariant())) {
                c^=b;for(int i=0;i<8;i++)c=(c>>1)^((c&1)!=0?0xedb88320U:0);
            }
            return c^0xffffffff;
        }
        static string Hash(byte[] b) {
            using(var s=SHA256.Create())return BitConverter.ToString(s.ComputeHash(b)).Replace("-","").ToLowerInvariant();
        }
        static void Word(Stream s,uint v){s.WriteByte((byte)(v>>24));s.WriteByte((byte)(v>>16));s.WriteByte((byte)(v>>8));s.WriteByte((byte)v);}
        static byte[] Bytes(IEnumerable<uint> words){using(var s=new MemoryStream()){foreach(uint w in words)Word(s,w);return s.ToArray();}}
        sealed class Record {public uint Id,Args;public byte[] Code;}
        static List<Record> Parse(byte[] b,bool preserveDuplicateIds=false) {
            if(Read(b,0)!=0x1badbabe)throw new InvalidDataException("Invalid script signature.");
            var rows=new List<Record>();int p=8;uint count=Read(b,4);
            if(count>4096)throw new InvalidDataException("Unexpected script record count.");
            var ids=new HashSet<uint>();
            for(int i=0;i<count;i++) {
                var row=new Record {Id=Read(b,p),Args=Read(b,p+4)};
                int n=checked((int)Read(b,p+8)*4);p+=12;
                if(n>b.Length-p || (!ids.Add(row.Id) && !preserveDuplicateIds))throw new InvalidDataException("Invalid script record.");
                row.Code=new byte[n];Buffer.BlockCopy(b,p,row.Code,0,n);p+=n;rows.Add(row);
            }
            if(p!=b.Length)throw new InvalidDataException("Trailing script bytes.");return rows;
        }
        static byte[] Pack(List<Record> rows) {
            using(var s=new MemoryStream()) {
                Word(s,0x1badbabe);Word(s,(uint)rows.Count);
                foreach(var r in rows){Word(s,r.Id);Word(s,r.Args);Word(s,(uint)(r.Code.Length/4));s.Write(r.Code,0,r.Code.Length);}
                return s.ToArray();
            }
        }
        static List<int> Tokens(byte[] b) {
            var positions=new List<int>();int p=0;
            while(p<b.Length) {
                positions.Add(p/4);uint kind=Read(b,p)&255;int size=4;
                if(kind==3 || kind==5 || kind==7 || kind==8 || kind==0x17 || kind==0x19 || kind==0x20)size=8;
                else if(kind==4) {
                    int end=Array.IndexOf(b,(byte)0,p+4);
                    if(end<0)throw new InvalidDataException("Unterminated script literal.");
                    size=((end+1-p+3)/4)*4;
                }else if(kind<1 || kind>0x22)throw new InvalidDataException("Unexpected script opcode.");
                p=checked(p+size);if(p>b.Length)throw new InvalidDataException("Truncated script token.");
            }
            return positions;
        }
        sealed class Fixup {public int Position,Target,Shift;public bool Local;}
        sealed class Injection {
            public List<uint> Words=new List<uint>();public List<Fixup> Fixups=new List<Fixup>();
            public void Add(params uint[] words){Words.AddRange(words);}
            public void Branch(int reg,int target,bool local=false) {
                Fixups.Add(new Fixup{Position=Words.Count,Target=target,Shift=16,Local=local});Words.Add((uint)(reg<<8)|0x1f);
            }
            public void Jump(int target,bool local=false) {
                Fixups.Add(new Fixup{Position=Words.Count,Target=target,Shift=8,Local=local});Words.Add(0x1d);
            }
        }
        static Injection Hook(params string[] names) {
            var i=new Injection();
            foreach(string name in names)i.Add(0x00001b07,Crc(name),0x00281b20,3);
            return i;
        }
        static uint CosmicFloat(double value){return BitConverter.ToUInt32(BitConverter.GetBytes((float)value),0);}
        static void ReplaceWord(byte[] code,int index,uint expected,uint value) {
            if(Read(code,index*4)!=expected)throw new InvalidDataException("Unexpected R3 roster script.");
            Buffer.BlockCopy(Bytes(new uint[]{value}),0,code,index*4,4);
        }
        static Injection RosterUnlockCheck(int indexRegister,int resultRegister) {
            var check=new Injection();
            check.Add(0x00002907,Crc("CosmicRosterUnlocked"),
                (uint)(42<<16|indexRegister<<8|6),0x012a2920,(uint)resultRegister);
            return check;
        }
        // The form ring and its hover lookup list only the forms that are not on a hotkey (table 4c9c726b, position to form
        // ID); the purchased tier must be checked against that form ID, not against the position in the list.
        static Injection RosterUnlockOfListed(int positionRegister,int resultRegister) {
            var check=new Injection();
            check.Add(0x00002b07,0x4c9c726b,(uint)(0x2a<<24|positionRegister<<16|0x2b<<8|0x18),
                0x00002907,Crc("CosmicRosterUnlocked"),0x012a2920,(uint)resultRegister);
            return check;
        }
        static void IfFourArms(Injection code,int formRegister,params uint[] body) {
            code.Add(0x00002a03,0x41980000,(uint)(43<<24|42<<16|formRegister<<8|0x10));
            code.Branch(43,code.Words.Count+1+body.Length,true);
            code.Add(body);
        }
        static Injection UpgradeWheelOrdinal(int register) {
            var ordinal=new Injection();
            IfFourArms(ordinal,register,(uint)(register<<8|3),0x41400000);
            return ordinal;
        }
        static uint[] ReadFourArmsUnlock(int resultRegister) {
            return new uint[]{
                0x00002a07,0x5976f1da,0x002b2a17,0x010b1e17,
                0x00002a03,0x41980000,(uint)(resultRegister<<24|42<<16|43<<8|0x18)
            };
        }
        static Injection AlbedoUpgradeText() {
            var tint=new Injection();
            tint.Add(0x00002907,Crc("overlay"),0x002a2917,Crc("cosmic_albedo_hud_enabled"),
                0x01292a20,43,0x00002c03,0x3f800000,0x2d2c2b10);
            tint.Branch(45,13,true);
            tint.Add(0x002e2206,0x00222306,0x00232e06);
            return tint;
        }
        static byte[] Relocate(byte[] code,Dictionary<int,Injection> insertions) {
            var positions=Tokens(code);var boundaries=new HashSet<int>(positions);boundaries.Add(code.Length/4);
            foreach(int p in insertions.Keys)if(!boundaries.Contains(p))throw new InvalidDataException("Hook inside script token.");
            Func<int,int> map=delegate(int p){int q=p;foreach(var i in insertions)if(i.Key<p)q+=i.Value.Words.Count;return q;};
            var output=new List<uint>();
            for(int i=0;i<positions.Count;i++) {
                int p=positions[i],next=i+1<positions.Count?positions[i+1]:code.Length/4;
                Injection added;
                if(insertions.TryGetValue(p,out added)) {
                    uint[] words=added.Words.ToArray();int start=output.Count;
                    foreach(var f in added.Fixups)words[f.Position]|=(uint)(f.Local?start+f.Target:map(f.Target))<<f.Shift;
                    output.AddRange(words);
                }
                uint value=Read(code,p*4),kind=value&255;
                if(kind==0x1d || kind==0x1e || kind==0x1f) {
                    int shift=kind==0x1d?8:16,target=(int)(value>>shift);
                    if(!boundaries.Contains(target))throw new InvalidDataException("Invalid original branch.");
                    value=(value&((1U<<shift)-1))|((uint)map(target)<<shift);
                }
                output.Add(value);for(int k=p+1;k<next;k++)output.Add(Read(code,k*4));
            }
            byte[] result=Bytes(output);var targets=new HashSet<int>(Tokens(result));targets.Add(result.Length/4);
            foreach(int p in Tokens(result)) {
                uint value=Read(result,p*4),kind=value&255;
                if((kind==0x1d || kind==0x1e || kind==0x1f) && !targets.Contains((int)(value>>(kind==0x1d?8:16))))
                    throw new InvalidDataException("Invalid relocated branch.");
            }
            return result;
        }
        static Injection EmptySlotGuard(int nextIteration) {
            var i=new Injection();
            i.Add(0x00002d07,Crc("gFormHotKey"),0x1f1d2d18,0x00201f17,Crc("formID"));
            // Present form -> original HUD path. Empty form -> original blank
            // portrait routine, then skip all gFormData[nil] reads.
            i.Branch(32,7,true);i.Jump(15,true);
            i.Add(0x00281806,0x00291d06,0x00001b07,Crc("CosmicEmptyAlienIcon"),0x02281b20,31);
            i.Jump(nextIteration);
            i.Fixups[1].Target=i.Words.Count;
            return i;
        }
        public static byte[] Frontend(byte[] original) {
            var rows=Parse(original);int patched=0;
            foreach(var r in rows)if(r.Id==Crc("GameplayMenu_Enter")) {
                if(r.Code.Length!=241*4)throw new InvalidDataException("Unexpected Gameplay menu.");
                var i=new Injection();
#if !COSMIC_HERO_TIME
                i.Add(
                    0x00000807,0x0fc54df4,0x00000905,Crc("cosmic_all_aliens_label"),
                    0x00001d07,Crc("overlay"),0x00281d06,0x001e1d17,Crc("cosmic_all_aliens_enabled"),0x01281e20,1,
                    0x00000203,0x3f800000,0x0a020110,
                    0x00000b07,Crc("CosmicToggleAllAliens"),
                    0x00280806,0x00290906,0x002a0a06,0x002b0b06,
                    0x00001e07,0xa6c36cbb,0x04281e20,3);
#endif
#if COSMIC_NATIVE_SETTINGS
                i.Add(0x00000807,0x0fc54df4,0x00000905,Crc("cosmic_wipe_label"),
                    0x00000a01,0x00000b07,Crc("CosmicWipeProgress"),0x00000c01,
                    0x00000207,Crc("Menu_AddOption"),0x05080220,3);
#endif
                r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{96,i}});patched++;
            }
            if(patched!=1)throw new InvalidDataException("Gameplay menu missing.");
            foreach(var r in rows)if(r.Id==Crc("pausemenu_enter"))
                r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{0,Hook("CosmicAlienRestore")}});
#if COSMIC_NATIVE_SETTINGS
            int inputPatched=0;
            foreach(var r in rows)if(r.Id==0x3b77a27e) {
                // Original Gameplay's pre-input handler consumes A to confirm
                // the whole settings screen. Let the standard option handler
                // receive A only on our fourth row. Keep B and every original
                // checkbox's confirmation/cancel behavior untouched.
                if(r.Args!=2 || r.Code.Length!=106*4)throw new InvalidDataException("Unexpected Gameplay input handler.");
                var guard=new Injection();
                guard.Add(0x001e0017,0x74a09b28,0x00001f03,
#if COSMIC_HERO_TIME
                    0x40400000,
#else
                    0x40800000,
#endif
                    0x201f1e10);
                guard.Branch(32,11,true);
                guard.Add(0x00220117,0xe585980f);
                guard.Branch(34,11,true);
                guard.Add(0x00002102,0x00002122);
                r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{0,guard}});inputPatched++;
            }
            if(inputPatched!=1)throw new InvalidDataException("Gameplay input handler missing.");
#endif
            rows.Add(new Record{Id=Crc("CosmicToggleAllAliens"),Args=1,Code=Bytes(new uint[]{
                0x00000507,Crc("overlay"),0x00000207,Crc("overlay"),0x00000217,Crc("cosmic_toggle_all_aliens"),0x01050020,1,0x21})});
            return Pack(rows);
        }
        internal static byte[] SettingsPreview(byte[] original,byte[] preview) {
            var stock=Parse(original);
            var rows=Parse(preview);
            var gameplay=stock.Find(r=>r.Id==Crc("GameplayMenu_Enter"));
            var target=rows.Find(r=>r.Id==Crc("GameplayMenu_Enter"));
            var input=rows.Find(r=>r.Id==0x3b77a27e);
            var sound=rows.Find(r=>r.Id==Crc("SoundMenu_Enter"));
            if(gameplay==null || target==null || input==null || sound==null ||
               gameplay.Code.Length!=241*4 || Read(gameplay.Code,123*4)!=0x00000507 ||
               Read(gameplay.Code,124*4)!=0x77f62458 ||
               Read(input.Code,0)!=0x001e0017 || Read(input.Code,12)!=0x40400000 ||
               Read(sound.Code,0)!=0x00000803 || Read(sound.Code,4)!=0x3f000000)
                throw new InvalidDataException("Unexpected original settings layout.");

            // Keep the original camera, vibration and menu callbacks. Put the
            // extra toggles and the confirmed reset after those stock rows.
            var additions=new Injection();
            foreach(string[] row in new[]{
                new[]{"cosmic_all_aliens_label","cosmic_all_aliens_enabled","CosmicToggleAllAliens"},
                new[]{"cosmic_hero_label","cosmic_hero_enabled","CosmicToggleHeroTime"},
                new[]{"cosmic_albedo_hud_label","cosmic_albedo_hud_enabled","CosmicToggleAlbedoHud"}}) {
                additions.Add(0x00000807,0x0fc54df4,0x00000905,Crc(row[0]),
                    0x00001d07,Crc("overlay"),0x00281d06,0x001e1d17,Crc(row[1]),0x01281e20,1,
                    0x00000203,0x3f800000,0x0a020110,0x00000b07,Crc(row[2]),
                    0x00280806,0x00290906,0x002a0a06,0x002b0b06,
                    0x00001e07,0xa6c36cbb,0x04281e20,3);
            }
            additions.Add(0x00000807,0x0fc54df4,0x00000905,Crc("cosmic_wipe_label"),
                0x00000a01,0x00000b07,Crc("CosmicWipeProgress"),0x00000c01,
                0x00000207,Crc("Menu_AddOption"),0x05080220,3);
            target.Code=Relocate(gameplay.Code,new Dictionary<int,Injection>{{123,additions}});
            // Raise the first row to leave space for the combined list.
            Buffer.BlockCopy(Bytes(new uint[]{0x3f266666}),0,target.Code,12*4,4);

            // The existing Confirm guard compares the selection with a fixed
            // Wipe Data index. Here Wipe Data is always the last menu option,
            // including when the original platform check omits Vibration.
            var lastRow=new Injection();
            lastRow.Add(0x001f0017,0x90274abc,0x00002003,0x3f800000,0x1f201f0b);
            input.Code=Relocate(input.Code,new Dictionary<int,Injection>{{4,lastRow}});

            // Keep the stock sound rows, live mixer callbacks, and cancel
            // snapshot. Move the three-row group lower within the panel.
            Buffer.BlockCopy(Bytes(new uint[]{0x3ee66666}),0,sound.Code,4,4);
            return Pack(rows);
        }

        internal static byte[] StyledGameplayPreview(byte[] original,byte[] preview,int legacy=0) {
            var stock=Parse(original);
            var rows=Parse(preview);
            var source=stock.Find(r=>r.Id==Crc("GameplayMenu_Enter"));
            var entry=rows.Find(r=>r.Id==Crc("GameplayMenu_Enter"));
            var video=rows.Find(r=>r.Id==Crc("CosmicVideoOptions"));
            var vibration=stock.Find(r=>r.Id==0xa096ad03);
            if(source==null || source.Code.Length!=241*4 || entry==null ||
               video==null || Read(video.Code,7*4)!=1 || vibration==null ||
               vibration.Code.Length!=41*4 || Read(vibration.Code,22*4)!=0x00010502)
                throw new InvalidDataException("Unexpected Gameplay preview callbacks.");

            string[] names={"pitch","yaw","vibration"};
            int[] getters={58,79,108};
            int[] ends={68,89,116};
            uint[] preferences={0x89299dc9,0x502823d8,0xbfb146c9};
            uint[] setters={0x000e859d,0x11c12fdd,Crc("CosmicPreviewVibration")};
            bool previous=legacy==1;
            var tick=new Injection();
            if(!previous)PreviewNative(tick,"cosmic_gameplay_begin_tick",0);
            for(int i=0;i<names.Length;i++) {
                // A nonnegative result is the new setting. Use the stock
                // callback and acknowledge only after the callback returns.
                PreviewNative(tick,"cosmic_gameplay_"+names[i]+"_value",2,legacy);
                tick.Add(0x00000403,0xbf800000,0x03040211);
                int noChange=tick.Fixups.Count;
                tick.Branch(3,0,true);
                // Stock checkboxes pass VM booleans. The bridge returns a numeric command.
                if(legacy==0 || (legacy==4 && i==2))tick.Add(0x00000403,0x3f800000,0x08040210);
                else tick.Add(0x00080206);
                tick.Add(0x00000207,setters[i],0x01080220,1);
                PreviewCapture(tick,source.Code,getters[i],ends[i],names[i],legacy==0?preferences[i]:0,legacy==4 && i==2);
                tick.Fixups[noChange].Target=tick.Words.Count;
            }
            PreviewNative(tick,"cosmic_gameplay_finish",2,legacy);
            tick.Add(0x00000403,0x3f800000,0x03040210);
            int stay=tick.Fixups.Count;
            tick.Branch(3,0,true);
            PreviewNative(tick,"popfunction",0);
            if(!previous)for(int i=8;i<video.Code.Length/4-1;i++)tick.Add(Read(video.Code,i*4));
            tick.Fixups[stay].Target=tick.Words.Count;
            tick.Add(0x21);
            foreach(var fix in tick.Fixups)tick.Words[fix.Position]|=(uint)fix.Target<<fix.Shift;

            var open=new Injection();
            for(int i=0;i<names.Length;i++)PreviewCapture(open,source.Code,getters[i],ends[i],names[i],legacy==0?preferences[i]:0,legacy==4 && i==2);
            foreach(var fix in open.Fixups)open.Words[fix.Position]|=(uint)fix.Target<<fix.Shift;
#if COSMIC_BEN_UPGRADES
            if(legacy==0) {
                open.Add(0x00001b07,Crc("CosmicMasterControlSync"));
                int skip=open.Words.Count;
                open.Add(0x00001b1f,0x00281b20,3);
                open.Words[skip]|=(uint)open.Words.Count<<16;
            }
#endif
            PreviewNative(open,"cosmic_gameplay_open",0);
            // Legacy preview restored Options before pushing the update callback.
            if(previous)for(int i=8;i<video.Code.Length/4-1;i++)open.Add(Read(video.Code,i*4));
            open.Add(0x00000507,Crc("overlay"),0x00000607,Crc("CosmicGameplayTick"),
                0x00000207,Crc("overlay"),0x00000217,Crc("pushfunction"),0x02050020,1,0x21);
            entry.Code=Bytes(open.Words);
            rows.Add(new Record{Id=Crc("CosmicGameplayTick"),Args=2,Code=Bytes(tick.Words)});
            var volumeIndependent=new List<uint>();
            // The trailing stock code animates a checkbox in the original
            // menu. The first part owns the actual rumble preference.
            for(int i=0;i<22;i++)volumeIndependent.Add(Read(vibration.Code,i*4));
            volumeIndependent.Add(0x21);
            rows.Add(new Record{Id=setters[2],Args=1,Code=Bytes(volumeIndependent)});
            return Pack(rows);
        }
        static void PreviewNative(Injection script,string name,uint result,int legacy=0) {
            script.Add(0x00000507,Crc("overlay"),0x00000207,Crc("overlay"),
                (legacy==2?0:result<<16)|0x00000217,Crc(name),0x01050220-(result==0?0x200u:0u),
                legacy==1 || result==0?1:result);
        }
        static void PreviewCapture(Injection script,byte[] source,int begin,int end,string name,uint preference,bool legacyVibration) {
            if(preference!=0)script.Add(0x00000507,0xe545a0c5,0x00020517,preference);
            else for(int i=begin;i<end;i++)script.Add(Read(source,i*4));
            if(preference!=0 || legacyVibration)script.Add(0x00010402,0x03040210);
            else script.Add(0x00000403,0x3f800000,0x03040210);
            int off=script.Fixups.Count;
            script.Branch(3,0,true);
            PreviewNative(script,"cosmic_gameplay_"+name+"_on",0);
            int done=script.Fixups.Count;
            script.Jump(0,true);
            script.Fixups[off].Target=script.Words.Count;
            PreviewNative(script,"cosmic_gameplay_"+name+"_off",0);
            script.Fixups[done].Target=script.Words.Count;
        }

        internal static byte[] StyledSoundPreview(byte[] preview,bool previous=false) {
            var rows=Parse(preview);
            var entry=rows.Find(r=>r.Id==Crc("SoundMenu_Enter"));
            var video=rows.Find(r=>r.Id==Crc("CosmicVideoOptions"));
            if(entry==null || entry.Code.Length!=188*4 || video==null || Read(video.Code,7*4)!=1)
                throw new InvalidDataException("Unexpected Sound preview callbacks.");

            string[] names={"music","sfx","voice"};
            uint[] preferences={0x3faa0027,0x2d16f1ee,0x1fdf5f40};
            uint[] setters={0xa3db69e6,0xcdfa48f8,0x252f93da};
            var open=new Injection();
            var tick=new Injection();
            PreviewNative(tick,"cosmic_sound_begin_tick",0);
            for(int i=0;i<names.Length;i++) {
                string capture="cosmic_sound_"+names[i]+"_read";
                SoundPreviewCapture(open,preferences[i],capture,previous);
                PreviewNative(tick,"cosmic_sound_"+names[i]+"_value",2);
                tick.Add(0x00000403,0xbf800000,0x03040211);
                int unchanged=tick.Fixups.Count;
                tick.Branch(3,0,true);
                tick.Add(0x00080206,0x00000207,setters[i],0x01080220,1);
                SoundPreviewCapture(tick,preferences[i],capture,previous);
                tick.Fixups[unchanged].Target=tick.Words.Count;
            }
            PreviewNative(tick,"cosmic_sound_finish",2);
            tick.Add(0x00000403,0x3f800000,0x03040210);
            int stay=tick.Fixups.Count;
            tick.Branch(3,0,true);
            PreviewNative(tick,"popfunction",0);
            for(int i=8;i<video.Code.Length/4-1;i++)tick.Add(Read(video.Code,i*4));
            tick.Fixups[stay].Target=tick.Words.Count;
            tick.Add(0x21);
            foreach(var fix in tick.Fixups)tick.Words[fix.Position]|=(uint)fix.Target<<fix.Shift;

            PreviewNative(open,"cosmic_sound_open",0);
            open.Add(0x00000507,Crc("overlay"),0x00000607,Crc("CosmicSoundTick"),
                0x00000207,Crc("overlay"),0x00000217,Crc("pushfunction"),0x02050020,1,0x21);
            entry.Code=Bytes(open.Words);
            rows.Add(new Record{Id=Crc("CosmicSoundTick"),Args=2,Code=Bytes(tick.Words)});
            return Pack(rows);
        }
        // Recognize menus written by the previous local audio preview.
        internal static byte[] LegacyCinematicVoiceVolume(byte[] frontend) {
            var rows=Parse(frontend);
            // Observe the same saved Voice value applied by the stock mixer.
            foreach(uint id in new uint[]{0x87e6bef2,0x252f93da,0x9dcb4a3d}) {
                var row=rows.Find(r=>r.Id==id);
                if(row==null)throw new InvalidDataException("Missing voice volume handler.");
                int position=Tokens(row.Code).Find(i=>(Read(row.Code,i*4)&255)==0x17 &&
                    Read(row.Code,(i+1)*4)==0x88380a7c);
                if(position==0 || (Read(row.Code,(position+2)*4)&255)!=0x20)
                    throw new InvalidDataException("Unexpected voice volume call.");
                // Run after the mixer call and reuse its scratch registers.
                uint call=Read(row.Code,(position+2)*4);
                uint frame=(call>>16)&255, scratch=(call>>8)&255;
                var capture=new Injection();
                capture.Add((scratch<<8)|7,0xe545a0c5,
                    ((frame+1)<<16)|(scratch<<8)|0x17,0x1fdf5f40,
                    (frame<<8)|7,Crc("overlay"),(scratch<<8)|7,Crc("overlay"),
                    (scratch<<8)|0x17,Crc("cosmic_sound_voice_read"),
                    0x02000020|(frame<<16)|(scratch<<8),Read(row.Code,(position+3)*4));
                row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{position+4,capture}});
            }
            return Pack(rows);
        }
        static void SoundPreviewCapture(Injection script,uint preference,string callback,bool previous) {
            script.Add(0x00000507,0xe545a0c5,0x00060517,preference,
                0x00000507,Crc("overlay"),previous?0x00000217u:0x00000517u,Crc(callback),0x02050020,1);
        }

        internal static byte[] StyledOptionsHub(byte[] preview) {
            var rows=Parse(preview);
            var entry=rows.Find(r=>r.Id==0xb4db5294);
            if(entry==null || entry.Args!=1 || Read(entry.Code,entry.Code.Length-4)!=0x21)
                throw new InvalidDataException("Unexpected Options entry.");

            var open=new Injection();
            // Identical predicate to the original Options Credits row.
            open.Add(0x00000307,0x56b55f63);
            open.Branch(3,0,true);
            PreviewNative(open,"cosmic_options_open_credits",0);
            open.Jump(0,true);
            open.Fixups[0].Target=open.Words.Count;
            PreviewNative(open,"cosmic_options_open",0);
            open.Fixups[1].Target=open.Words.Count;
            open.Add(0x00000507,Crc("overlay"),0x00000607,Crc("CosmicOptionsHubTick"),
                0x00000207,Crc("overlay"),0x00000217,Crc("pushfunction"),0x02050020,1);
            entry.Code=Relocate(entry.Code,new Dictionary<int,Injection>{{entry.Code.Length/4-1,open}});

            uint[] actions={Crc("GameplayMenu_Enter"),Crc("SoundMenu_Enter"),Crc("CosmicVideoOptions"),0x572245a7,Crc("MenuStack_Pop")};
            var tick=new Injection();
            PreviewNative(tick,"cosmic_options_poll",2);
            for(int i=0;i<actions.Length;i++) {
                tick.Add(0x00000403,BitConverter.ToUInt32(BitConverter.GetBytes((float)(i+1)),0),0x03040210);
                int next=tick.Fixups.Count;
                tick.Branch(3,0,true);
                if(i>=3)PreviewNative(tick,"popfunction",0);
                if(i<4) {
                    // Original menu callbacks expect the parent to be hidden before entering.
                    tick.Add(0x00000507,0x8610f32e,0x00000602,
                        0x00000207,Crc("Menu_Show"),0x02050220,1,
                        0x00010502,0x00000207,actions[i],0x01050220,1);
                } else {
                    tick.Add(0x00000207,actions[i],0x00050220,1);
                    // Back to the title menu after a language change: rebuild it so its text is drawn anew
                    // (the same pop-and-enter the cheat refresh uses, with the shared backdrop kept alive).
                    PreviewNative(tick,"cosmic_language_dirty",2);
                    tick.Add(0x00000403,0x3f800000,0x03040210);
                    int rebuilt=tick.Fixups.Count;
                    tick.Branch(3,0,true);
                    tick.Add(0x00001703,0x3f800000,0x00001708,KeepCheatBackdrop,
                        0x00000207,Crc("MenuStack_Pop"),0x00050220,1,
                        0x00000207,Crc("MainMenuText_Enter"),0x00050220,1,
                        0x00001701,0x00001708,KeepCheatBackdrop);
                    tick.Fixups[rebuilt].Target=tick.Words.Count;
                }
                tick.Add(0x21);
                tick.Fixups[next].Target=tick.Words.Count;
            }
            tick.Add(0x21);
            foreach(var fix in tick.Fixups)tick.Words[fix.Position]|=(uint)fix.Target<<fix.Shift;
            rows.Add(new Record{Id=Crc("CosmicOptionsHubTick"),Args=2,Code=Bytes(tick.Words)});
            return Pack(rows);
        }

        // A distinct anchor identifies the compact Pause Menu in the shared menu script.
        const uint CompactPauseAnchor=0x3f0c0000; // .546875
        // .066 per row before the Photo Mode row; .060 with it, so seven rows end above the points readout.
        static uint CompactPausePitch{get{return PhotoPauseRow?0x3d75c28fu:0x3d872b02u;}}

        // CheatEntered rebuilds the title menu after updating unlocks. Keep the
        // shared animated backdrop alive across its second stack pop.
        static readonly uint KeepCheatBackdrop=Crc("CosmicKeepCheatBackdrop");

        internal static byte[] PreserveCheatBackdropOnRefresh(byte[] frontend) {
            var rows=Parse(frontend);
            var cheat=rows.Find(r=>r.Id==Crc("CheatEntered"));
            if(cheat==null || cheat.Code.Length!=703*4 ||
                Read(cheat.Code,693*4)!=0x02be141f ||
                Read(cheat.Code,695*4)!=Crc("MenuStack_Pop") ||
                Read(cheat.Code,699*4)!=Crc("MainMenuText_Enter"))
                throw new InvalidDataException("Unexpected title cheat refresh.");
            var begin=new Injection();
            begin.Add(0x00001703,0x3f800000,0x00001708,KeepCheatBackdrop);
            var end=new Injection();
            end.Add(0x00001701,0x00001708,KeepCheatBackdrop);
            cheat.Code=Relocate(cheat.Code,new Dictionary<int,Injection>{{694,begin},{698,end}});
            return Pack(rows);
        }

        internal static byte[] GuardCheatBackdropCleanup(byte[] menu) {
            var rows=Parse(menu);
            var destroy=rows.Find(r=>r.Id==0xf4919bc5);
            if(destroy==null || Read(destroy.Code,100*4)!=Crc("MenuIntro_Destroy") ||
                Read(destroy.Code,104*4)!=0xd0cf7cb9)
                throw new InvalidDataException("Unexpected title backdrop cleanup.");
            var guard=new Injection();
            guard.Add(0x00000c07,KeepCheatBackdrop);
            guard.Branch(12,4,true);
            guard.Jump(103);
            destroy.Code=Relocate(destroy.Code,new Dictionary<int,Injection>{{99,guard}});
            return Pack(rows);
        }

        internal static byte[] AlignPauseHighlight(byte[] menu) {
            var rows=Parse(menu);
            // The stock routines position the glow on initial selection and on
            // subsequent selection changes using separate copies of the pitch.
            foreach(uint id in new uint[]{0x44c22a0d,0x7f9ba68e}) {
                var row=rows.Find(r=>r.Id==id);
                bool initial=id==0x44c22a0d;
                int pitch=initial?72:61;
                uint pitchLoad=initial?0x00000c03u:0x00001003u;
                uint anchorReg=initial?5u:6u;
                if(row==null || Read(row.Code,pitch*4)!=pitchLoad ||
                    Read(row.Code,(pitch+1)*4)!=0x3d99999a)
                    throw new InvalidDataException("Unexpected menu highlight position code.");
                var choose=new Injection();
                choose.Add(0x00002d03,CompactPauseAnchor,0x2e2d0010|(anchorReg<<8));
                choose.Branch(46,0,true);
                choose.Add(pitchLoad,CompactPausePitch);
                choose.Fixups[0].Target=choose.Words.Count;
                row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{pitch+2,choose}});
            }
            return Pack(rows);
        }

        internal static byte[] MenuCursorHooks(byte[] frontend) {
            var rows=Parse(frontend);
            var pause=rows.Find(row=>row.Id==Crc("pausemenu_enter"));
            var resume=rows.Find(row=>row.Id==Crc("pausemenu_exit"));
            if(pause==null || resume==null)throw new InvalidDataException("Pause menu lifecycle missing.");
            var opening=new Injection();
            PreviewNative(opening,"cosmic_mouse_pause_menu",0);
            var closing=new Injection();
            PreviewNative(closing,"cosmic_mouse_resume_game",0);
            pause.Code=Relocate(pause.Code,new Dictionary<int,Injection>{{0,opening}});
            resume.Code=Relocate(resume.Code,new Dictionary<int,Injection>{{0,closing}});
            return Pack(rows);
        }

        // Stock menus (title, Level Select, Cheats, pause and their submenus)
        // share one input routine. Before it reads the pad, ask the bridge
        // which row is under the mouse and whether it was clicked.
        internal static byte[] MenuMouseHooks(byte[] menu) {
            const uint selectedField=0x74a09b28;
            var rows=Parse(menu);
            var input=rows.Find(r=>r.Id==0x4226eb33);
            if(input==null || input.Code.Length!=271*4 ||
                Read(input.Code,20*4)!=0x00030117 || Read(input.Code,21*4)!=0x121e04c6 ||
                Read(input.Code,46*4)!=0x00000f07 || Read(input.Code,57*4)!=0x00100106 ||
                Read(input.Code,62*4)!=0x00010e1d ||
                Read(input.Code,220*4)!=0x00030017 || Read(input.Code,221*4)!=Crc("options"))
                throw new InvalidDataException("Unexpected menu input routine.");
            var mouse=new Injection();
            // Same lock test as every stock input branch.
            mouse.Add(0x002c0017,0xe5a0165e,0x00002d02,0x2e2d2c10);
            int locked=mouse.Fixups.Count;
            mouse.Branch(46,0,true);
            mouse.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_menu_poll"));
            // Skip until the bridge registry has added the PC callbacks.
            int unregistered=mouse.Fixups.Count;
            mouse.Branch(30,0,true);
            mouse.Add(0x00290017,0x90274abc,0x002a0017,selectedField,0x002b0017,0xb87458ce,
                0x04281e20,12,0x00000d03,0,0x0e0d0c10);
            int hovered=mouse.Fixups.Count;
            mouse.Branch(14,0,true);
            int unchanged=mouse.Fixups.Count;
            mouse.Jump(0,true);
            mouse.Fixups[hovered].Target=mouse.Words.Count;
            // New row: store it, play the stock move sound, then refresh with a
            // synthetic Down press so the stock glow slides to the row as well.
            mouse.Add(0x000c0019,selectedField);
            for(int i=46;i<57;i++)mouse.Add(Read(input.Code,i*4));
            mouse.Add(0x00001016,0x00011102,0x00111019,0xeebfc3e9);
            for(int i=58;i<62;i++)mouse.Add(Read(input.Code,i*4));
            // The glow animation locks input; a pending click confirms afterwards.
            int moved=mouse.Fixups.Count;
            mouse.Jump(0,true);
            mouse.Fixups[unchanged].Target=mouse.Words.Count;
            mouse.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_menu_click"),0x01281e20,12,
                0x00000d03,0,0x0e0d0c10);
            // A click runs the stock confirm branch for the selected row.
            mouse.Branch(14,220);
            mouse.Fixups[locked].Target=mouse.Fixups[unregistered].Target=
                mouse.Fixups[moved].Target=mouse.Words.Count;
            input.Code=Relocate(input.Code,new Dictionary<int,Injection>{{20,mouse}});
            return Pack(rows);
        }

        static uint FloatWord(float value){return BitConverter.ToUInt32(BitConverter.GetBytes(value),0);}
        // Level Select (misscr.ds) turns its level wheel from the stick angle.
        // A mouse over the ring supplies its own angle, and a click confirms.
        internal static byte[] LevelSelectMouseHooks(byte[] misscr) {
            var rows=Parse(misscr);
            var enter=rows.Find(r=>r.Id==Crc("LevelSelect_Enter"));
            var wheel=rows.Find(r=>r.Id==0x05cd2401);
            var input=rows.Find(r=>r.Id==0x2b451513);
            uint centerX=FloatWord(.35f),centerY=FloatWord(.485f);
            if(enter==null || Read(enter.Code,56*4)!=0x00001603 || Read(enter.Code,57*4)!=centerX ||
                Read(enter.Code,58*4)!=0x00001703 || Read(enter.Code,59*4)!=centerY ||
                wheel==null || wheel.Code.Length!=99*4 || Read(wheel.Code,12*4)!=0x00100106 ||
                Read(wheel.Code,30*4)!=0x00100006 ||
                input==null || input.Code.Length!=331*4 || Read(input.Code,249*4)!=0x00020117 ||
                Read(input.Code,250*4)!=0xe585980f || Read(input.Code,251*4)!=0x00000b07)
                throw new InvalidDataException("Unexpected Level Select wheel.");
            var angle=new Injection();
            angle.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_wheel_poll"));
            int unregistered=angle.Fixups.Count;
            angle.Branch(30,0,true);
            angle.Add(0x00002903,centerX,0x00002a03,centerY,0x03281e20,12,
                0x00000d03,FloatWord(-1),0x0e0d0c10);
            // -1: the mouse did not move onto the ring; keep the stick path.
            int stick=angle.Fixups.Count;
            angle.Branch(14,0,true);
            int keep=angle.Fixups.Count;
            angle.Jump(0,true);
            angle.Fixups[stick].Target=angle.Words.Count;
            // Same slot lookup and selection as a fully deflected stick.
            angle.Add(0x00030c06);
            angle.Jump(30);
            angle.Fixups[unregistered].Target=angle.Fixups[keep].Target=angle.Words.Count;
            wheel.Code=Relocate(wheel.Code,new Dictionary<int,Injection>{{12,angle}});

            var click=new Injection();
            click.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_wheel_click"));
            int missing=click.Fixups.Count;
            click.Branch(30,0,true);
            // Confirm = stock button OR a click on the ring (r2 feeds the stock test).
            click.Add(0x01281e20,12,0x00000d03,FloatWord(1),0x0e0d0c10,0x020e0215);
            click.Fixups[missing].Target=click.Words.Count;
            input.Code=Relocate(input.Code,new Dictionary<int,Injection>{{251,click}});
            return Pack(rows);
        }

        // Circular-display wheels read their centre and radius from the wheel
        // itself (fields set by the 0x5c7f3148 constructor).
        static Injection RingAngle(int angleTarget,bool loadSelection) {
            var angle=new Injection();
            angle.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_ring_poll"));
            int unregistered=angle.Fixups.Count;
            angle.Branch(30,0,true);
            angle.Add(0x00290017,0xf05768d1,0x002a0017,0x48eb0fb4,0x002b0017,Crc("radius"),
                0x04281e20,12,0x00000d03,FloatWord(-1),0x0e0d0c10);
            int stick=angle.Fixups.Count;
            angle.Branch(14,0,true);
            int keep=angle.Fixups.Count;
            angle.Jump(0,true);
            angle.Fixups[stick].Target=angle.Words.Count;
            angle.Add(0x00030c06);
            if(loadSelection)angle.Add(0x00050017,0x251d339d);
            angle.Jump(angleTarget);
            angle.Fixups[unregistered].Target=angle.Fixups[keep].Target=angle.Words.Count;
            return angle;
        }
        // Upgrades (CharacterUpgradeSelectScreen) and form assignment wheels.
        // The Four Arms bridge also edits the upgrade routines, only after these sites.
        internal static byte[] CircularWheelMouseHooks(byte[] circdisp) {
            var rows=Parse(circdisp);
            var upgrades=rows.Find(r=>r.Id==0xe5e99c9c);
            var forms=rows.Find(r=>r.Id==0xed68ca65);
            var tick=rows.Find(r=>r.Id==0x53573a0e);
            if(upgrades==null || upgrades.Code.Length<217*4 || Read(upgrades.Code,0)!=0x00130106 ||
                Read(upgrades.Code,37*4)!=0x00130006 || Read(upgrades.Code,38*4)!=0x00140306 ||
                forms==null || forms.Code.Length!=68*4 || Read(forms.Code,0)!=0x000b0106 ||
                Read(forms.Code,38*4)!=0x00000803 || Read(forms.Code,43*4)!=0x000b0006 ||
                tick==null || tick.Code.Length<175*4 || Read(tick.Code,31*4)!=0x00090006 ||
                Read(tick.Code,32*4)!=0x00000607 || Read(tick.Code,33*4)!=0x89b23d71 ||
                Read(tick.Code,41*4)!=0x00090006 || Read(tick.Code,42*4)!=0x00000607 ||
                Read(tick.Code,43*4)!=0x0dcc555d || Read(tick.Code,46*4)!=0x00000607)
                throw new InvalidDataException("Unexpected circular display input.");
            // Same slot lookup as a fully deflected stick.
            upgrades.Code=Relocate(upgrades.Code,new Dictionary<int,Injection>{{0,RingAngle(37,false)}});
            forms.Code=Relocate(forms.Code,new Dictionary<int,Injection>{{0,RingAngle(38,true)}});

            // Left click is also bound to X (Auto Upgrade); a click on the
            // wheel must not open that prompt, so skip X while it is held.
            var held=new Injection();
            held.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_button_held"));
            int noHeld=held.Fixups.Count;
            held.Branch(30,0,true);
            held.Add(0x01281e20,12,0x00000d03,FloatWord(1),0x0e0d0c10);
            int released=held.Fixups.Count;
            held.Branch(14,0,true);
            held.Jump(41);
            held.Fixups[noHeld].Target=held.Fixups[released].Target=held.Words.Count;
            // Confirm = stock button OR a click on the ring.
            var click=new Injection();
            click.Add(0x00002807,Crc("overlay"),0x001e2817,Crc("cosmic_mouse_wheel_click"));
            int missing=click.Fixups.Count;
            click.Branch(30,0,true);
            click.Add(0x01281e20,12,0x00000d03,FloatWord(1),0x0e0d0c10,0x020e0215);
            click.Fixups[missing].Target=click.Words.Count;
            tick.Code=Relocate(tick.Code,new Dictionary<int,Injection>{{31,held},{46,click}});
            return Pack(rows);
        }

        // An earlier build of MenuMouseHooks: identical except the hooked routine.
        internal static bool IsMenuMouseVariant(byte[] current,byte[] unhooked) {
            List<Record> rows,stock;
            try{rows=Parse(current);stock=Parse(unhooked);}catch(InvalidDataException){return false;}
            if(rows.Count!=stock.Count)return false;
            byte[] poll=Bytes(new uint[]{Crc("cosmic_mouse_menu_poll")});
            for(int i=0;i<rows.Count;i++) {
                if(rows[i].Id!=stock[i].Id || rows[i].Args!=stock[i].Args)return false;
                if(rows[i].Id!=0x4226eb33) {
                    if(Hash(rows[i].Code)!=Hash(stock[i].Code))return false;
                    continue;
                }
                bool hooked=false;
                for(int p=0;p+4<=rows[i].Code.Length && !hooked;p+=4)
                    hooked=Read(rows[i].Code,p)==Read(poll,0);
                if(!hooked)return false;
            }
            return true;
        }

        internal static byte[] AlignPauseMenu(byte[] frontend,bool previous=false) {
            const uint menuAnchorField=0xb87458ce, optionCountField=0x90274abc;
            uint negativePitchAdjustment=PhotoPauseRow?0xbc75c28fu:0xbc1374bc; // -.015 (pitch .060) or -.009 (pitch .066)
            var rows=Parse(frontend);
            var pause=rows.Find(r=>r.Id==Crc("pausemenu_enter"));
            if(pause==null)throw new InvalidDataException("Pause menu missing.");
            int anchors=0,calls=0;
            var hooks=new Dictionary<int,Injection>();
            uint addOption=Crc("Menu_AddOption");
            foreach(int word in Tokens(pause.Code)) {
                uint op=Read(pause.Code,word*4);
                if((op&255)==3 && Read(pause.Code,(word+1)*4)==0x3f166666) {
                    Buffer.BlockCopy(Bytes(new uint[]{previous?0x3f10cccc:CompactPauseAnchor}),0,pause.Code,(word+1)*4,4);
                    anchors++;
                }
                if(previous || (op&255)!=7 || Read(pause.Code,(word+1)*4)!=addOption)continue;
                if(Read(pause.Code,(word+2)*4)!=0x050d0a20)
                    throw new InvalidDataException("Unexpected pause option call.");
                // Stock Menu_AddOption subtracts .075 times the row index.
                // Offset the anchor by .009 times the number of rows already added.
                // The live count also handles the optional Upgrade Forms row.
                var before=new Injection();
                before.Add(0x002d0d17,optionCountField,0x00002e03,negativePitchAdjustment,
                    0x2f2e2d0c,0x00003003,CompactPauseAnchor,0x312f300b,0x00310d19,menuAnchorField);
                hooks.Add(word,before);
                var after=new Injection();
                after.Add(0x00003003,CompactPauseAnchor,0x00300d19,menuAnchorField);
                hooks.Add(word+4,after);
                calls++;
            }
            if(anchors!=1 || (!previous && calls!=(PhotoPauseRow?7:6)))throw new InvalidDataException("Unexpected pause menu layout.");
            if(!previous)pause.Code=Relocate(pause.Code,hooks);
            return Pack(rows);
        }

        static readonly string[] StockGameplayNames={"pitch","yaw","vibration"};
        static readonly uint[] StockGameplayFields={0x89299dc9,0x502823d8,0xbfb146c9};
        static Injection LauncherGameplayOverrides() {
            var code=new Injection();
            // Settings initialization can run before the PC registry is ready.
            code.Add(0x00000507,Crc("overlay"));
            code.Branch(5,0,true);
            code.Add(0x00020517,Crc("cosmic_gameplay_pitch_preference"));
            code.Branch(2,0,true);
            for(int row=0;row<StockGameplayFields.Length;row++) {
                PreviewNative(code,"cosmic_gameplay_"+StockGameplayNames[row]+"_preference",2);
                code.Add(0x00000403,0xbf800000,0x03040211);
                int unset=code.Fixups.Count;
                code.Branch(3,0,true);
                code.Add(0x00000403,0x3f800000,0x08040210,
                    0x00000507,0xe545a0c5,0x00080519,StockGameplayFields[row]);
                code.Fixups[unset].Target=code.Words.Count;
            }
            code.Fixups[0].Target=code.Words.Count;
            code.Fixups[1].Target=code.Words.Count;
            return code;
        }
        internal static byte[] SyncLauncherGameplay(byte[] data,bool globals=false) {
            var rows=Parse(data);
            var load=rows.Find(r=>r.Id==(globals?0xa4a8ae6eu:0x87e6bef2u));
            int boundary=globals?69:75;
            if(load==null || Read(load.Code,boundary*4)!=(globals?0x00000307u:0x00000707u) ||
                Read(load.Code,(boundary+1)*4)!=0xd45e5cfe)
                throw new InvalidDataException("Unexpected stock gameplay settings initialization.");
            load.Code=Relocate(load.Code,new Dictionary<int,Injection>{{boundary,LauncherGameplayOverrides()}});
            if(!globals) {
                var confirm=rows.Find(r=>r.Id==0x3b77a27e);
                if(confirm==null)throw new InvalidDataException("Missing stock Gameplay confirmation.");
                int confirmAt=-1;
                foreach(int word in Tokens(confirm.Code))
                    if(Read(confirm.Code,word*4)==0x00000907 && Read(confirm.Code,(word+1)*4)==0x2712f51f &&
                       Read(confirm.Code,(word+3)*4)==0x98b5b218)confirmAt=word;
                if(confirmAt<0)throw new InvalidDataException("Unexpected stock Gameplay confirmation.");
                var save=new Injection();
                for(int row=0;row<StockGameplayFields.Length;row++)
                    PreviewCapture(save,load.Code,0,0,StockGameplayNames[row],StockGameplayFields[row],false);
                PreviewNative(save,"cosmic_gameplay_save_stock",0);
                confirm.Code=Relocate(confirm.Code,new Dictionary<int,Injection>{{confirmAt,save}});
            }
            return Pack(rows);
        }

        // The pause menu's Photo Mode row (script row, text label, native callback). Cleared only to rebuild the previous script/text.
        internal static bool PhotoPauseRow=true;
        public static byte[] English(byte[] original,bool legacyLabel=false) {
            using(var s=new MemoryStream()) {
                s.Write(original,0,original.Length);
#if COSMIC_BEN_UPGRADES
                byte[] label=Encoding.ASCII.GetBytes(legacyLabel?"ALL ALIENS\0":"MASTER CONTROL\0");
#else
                byte[] label=Encoding.ASCII.GetBytes("ALL ALIENS\0");
#endif
                Word(s,Crc("cosmic_all_aliens_label"));Word(s,(uint)label.Length);s.Write(label,0,label.Length);
                if(PhotoPauseRow) {
                    byte[] photo=Encoding.ASCII.GetBytes("PHOTO MODE\0");
                    Word(s,Crc("cosmic_photo_mode_label"));Word(s,(uint)photo.Length);s.Write(photo,0,photo.Length);
                }
                return s.ToArray();
            }
        }
#if COSMIC_ULTIMATE_VOICES
        internal static byte[] VoiceResolver(byte[] original) {
            var rows=Parse(original);int found=0;uint saved=Crc("CosmicOriginalUltimateVoiceResolver");
            foreach(var row in rows) {
                if(row.Id==saved)throw new InvalidDataException("Voice resolver already wrapped.");
                if(row.Id==0xe8c0396d){if(row.Args!=2)throw new InvalidDataException("Unexpected voice resolver arguments.");row.Id=saved;found++;}
            }
            if(found!=1)throw new InvalidDataException("Original voice resolver missing.");
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("CosmicUltimateVoiceResolver.bin")) {
                if(stream==null)throw new InvalidDataException("Voice resolver resource missing.");
                using(var memory=new MemoryStream()){stream.CopyTo(memory);rows.AddRange(Parse(memory.ToArray()));}
            }
            return Pack(rows);
        }
#endif
#if COSMIC_DISCORD_PRESENCE
#if COSMIC_VILGAX_ALIENS
        internal static byte[] WayBigMission(byte[] mission) {
            var rows=Parse(mission,true);
            int found=0;
            foreach(var row in rows)if(row.Id==0xbfeb2227) {
                // The boss entry clears inputmgr callback 1. Substitute our
                // three-argument callback and keep the stock exit restoration.
                if(row.Args!=0 || row.Code.Length!=78*4 ||
                   Read(row.Code,55*4)!=0x7bfab3f7 ||
                   Read(row.Code,57*4)!=0x3f800000 ||
                   Read(row.Code,58*4)!=0x00000b01 ||
                   Read(row.Code,62*4)!=0xf76d228d)
                    throw new InvalidDataException("Unexpected Way Big input callback site.");
                var callback=new Injection();
                callback.Add(0x00000b07,Crc("CosmicWayBigUpdate"));
                row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{59,callback}});
                found++;
            }
            if(found!=1)throw new InvalidDataException("Way Big input callback site missing.");
            return Pack(rows);
        }
#endif
        internal static byte[] PresenceMission(byte[] original,string level) {
            // The hash-pinned l_rush script contains an unrelated duplicate ID.
            // Preserve all records in order; still require our entry exactly once.
            var rows=Parse(original,true);uint entry=DiscordPresencePatch.Entries[level];int found=0;
            foreach(var row in rows)if(row.Id==entry) {
                if(row.Args!=1)throw new InvalidDataException("Unexpected mission entry arguments.");
                row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{0,Hook("CosmicPresence_"+level)}});found++;
            }
            if(found!=1)throw new InvalidDataException("Mission entry missing.");return Pack(rows);
        }
#endif
        // Every original Ultimate attack carries an "instakill" property
        // (crc32 0x1ca4c331), so any hit defeats an ordinary enemy. Remove it
        // and set Ultimate damage above the normal forms' instead: light hits
        // 0.45 -> 0.35 (normal forms use 0.2), specials 1.0 -> 1.75.
        static readonly string[] UltimateAttackFiles={"atk_ub.ddf","atk_ue.ddf","atk_uf.ddf","atk_uh.ddf","atk_us.ddf"};
        static readonly string[] UltimateAttackHashes={
            "efdfb1959300837752ca2b0233a5c19e0bad4bc802b17c87a7cd062ab6137c5b",
            "627c17fb0646e8c44e8a56aa9a7cbe5aaff4d730fc1031b1805db8b0ef877f6b",
            "edebecb3c166fb66e1cbc7f0ecda814f81aa3a903cb388fd412301902b9cfc87",
            "75a1f4d3763fac20ae25c4dfc08029c7318132dcffc6dd45dd147f6fc8b04a58",
            "91959f4e7f36d42601c98a0aeb08faeb58cf820041c5ade670083fc565757ec4"};
        const uint Instakill=0x1ca4c331;
        static void PutWord(byte[] b,int p,uint v){Buffer.BlockCopy(Bytes(new uint[]{v}),0,b,p,4);}
        internal static byte[] BalanceUltimateAttacks(byte[] original) {
            // Records are 224 bytes; word 15 is damage, word 45 counts the
            // property pairs stored from word 46.
            if(Read(original,0)!=0x1badbabe || (original.Length-4)%224!=0)throw new InvalidDataException("Unexpected Ultimate attack table.");
            var data=(byte[])original.Clone();int removed=0;
            for(int record=4;record<data.Length;record+=224) {
                int damage=record+15*4;uint value=Read(data,damage);
                if(value==FloatWord(0.45f))PutWord(data,damage,FloatWord(0.35f));
                else if(value==FloatWord(1f))PutWord(data,damage,FloatWord(1.75f));
                int count=(int)Read(data,record+45*4);
                if(count<0 || count>5)throw new InvalidDataException("Unexpected Ultimate attack properties.");
                var kept=new List<uint>();
                for(int i=0;i<count;i++) {
                    uint key=Read(data,record+(46+2*i)*4),setting=Read(data,record+(47+2*i)*4);
                    if(key==Instakill){removed++;continue;}
                    kept.Add(key);kept.Add(setting);
                }
                PutWord(data,record+45*4,(uint)(kept.Count/2));
                for(int i=0;i<10;i++)PutWord(data,record+(46+i)*4,i<kept.Count?kept[i]:0);
            }
            if(removed==0)throw new InvalidDataException("Original Ultimate instakill missing.");
            return data;
        }
        // Ultimate abilities originally cost no energy, so they could be used
        // without limit. Hero Time shows the Ultimate timer on the energy bar
        // and turns spent energy into transformation time, so give each of the
        // four ability slots a cost in seconds of the 60-second timer, cheapest
        // where the normal forms' own cost for that slot is lowest.
        static readonly Dictionary<uint,float> UltimateAbilitySeconds=new Dictionary<uint,float>{
            {0x549d5666,4f},{0x239a66f0,6f},{0xba93374a,8f},{0xcaf9c3c5,10f}};
        const uint SpecialAttack=0x4c6b3fe3;
        internal static byte[] AddUltimateAbilityCosts(byte[] balanced,bool clear=false) {
            var data=(byte[])balanced.Clone();int costed=0;
            for(int record=4;record<data.Length;record+=224) {
                int count=(int)Read(data,record+45*4);bool special=false;
                for(int i=0;i<count;i++)if(Read(data,record+(46+2*i)*4)==SpecialAttack)special=true;
                float seconds;
                if(!special || !UltimateAbilitySeconds.TryGetValue(Read(data,record+40*4),out seconds))continue;
                if(!clear && Read(data,record+42*4)!=0)throw new InvalidDataException("Unexpected Ultimate ability cost.");
                PutWord(data,record+42*4,clear?0:FloatWord(seconds/60f));costed++;
            }
            if(costed!=4)throw new InvalidDataException("Unexpected Ultimate ability slots.");
            return data;
        }
#if COSMIC_HERO_TIME
        // Earlier Hero Time builds differ from this one only in Hero Time's own
        // authored functions; every original row must still match exactly.
        static bool EarlierHeroTime(byte[] current,byte[] updated) {
            List<Record> installed,expected;
            try{installed=Parse(current);expected=Parse(updated);}catch(InvalidDataException){return false;}
            var authored=new HashSet<uint>();
            foreach(string resource in new[]{"CosmicHeroTime.bin","CosmicAllAliens.bin"})
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
            using(var memory=new MemoryStream()){stream.CopyTo(memory);foreach(var row in Parse(memory.ToArray()))authored.Add(row.Id);}
            var rows=new Dictionary<uint,Record>();
            foreach(var row in expected)if(!authored.Contains(row.Id))rows[row.Id]=row;
            int matched=0;
            foreach(var row in installed) {
                if(authored.Contains(row.Id))continue;
                Record match;
                if(!rows.TryGetValue(row.Id,out match) || match.Args!=row.Args || Hash(match.Code)!=Hash(row.Code))return false;
                matched++;
            }
            return matched==rows.Count;
        }
#endif
        static void EnsureUltimateBalance(string scripts) {
            for(int i=0;i<UltimateAttackFiles.Length;i++) {
                string path=Path.Combine(scripts,UltimateAttackFiles[i]),backup=path+".cosmic-original";
                byte[] original=File.ReadAllBytes(File.Exists(backup)?backup:path);
                if(Hash(original)!=UltimateAttackHashes[i])throw new InvalidDataException("Unsupported original attack table: "+UltimateAttackFiles[i]);
                byte[] damage=BalanceUltimateAttacks(original),updated=AddUltimateAbilityCosts(damage),current=File.ReadAllBytes(path);
                if(Hash(current)==Hash(updated))continue;
                // Earlier builds differ only in the ability costs written here.
                bool earlier=false;
                try{earlier=current.Length==damage.Length && Hash(AddUltimateAbilityCosts(current,true))==Hash(damage);}catch(InvalidDataException){}
                if(Hash(current)!=Hash(original) && !earlier)throw new IOException("Another version modified "+UltimateAttackFiles[i]+". Import into a fresh folder.");
                if(!File.Exists(backup))File.WriteAllBytes(backup,original);
                string temporary=path+".cosmic-new";
                File.WriteAllBytes(temporary,updated);
                File.Replace(temporary,path,null);
            }
        }
        internal sealed class ImportedForm {
            public string Folder,Name;
            public int Id;
            // Forms 20 to 23 are roster aliens; Ultimate forms (24 and up) are reached by transforming.
            public bool OnWheel {get{return Id>=20 && Id<=23;}}
        }
#if !COSMIC_VILGAX_ALIENS
        // The Vilgax Attacks aliens bridge (launcher/vilgax) supplies these.
        static int ImportedLimit=int.MaxValue;
        internal static List<ImportedForm> ImportedForms(string installation){return new List<ImportedForm>();}
        internal static void EnsureImportedRecords(string game){}
        static bool EarlierImport(byte[] current,byte[] updated,List<ImportedForm> forms){return false;}
#endif
#if COSMIC_BEN_UPGRADES
        static List<Record> ReadBenProgram(string name) {
            using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream(name)) {
                if(stream==null)throw new InvalidDataException("Missing Ben upgrade program.");
                using(var memory=new MemoryStream()){stream.CopyTo(memory);return Parse(memory.ToArray());}
            }
        }
        static byte[] UpgradeBenGlobals(byte[] original) {
            var rows=Parse(original);
            foreach(var replacement in ReadBenProgram("CosmicBenUpgradeGlobals.bin")) {
                var row=rows.Find(r=>r.Id==replacement.Id);
                if(row==null)rows.Add(replacement);
                else {
                    if(row.Args!=replacement.Args)throw new InvalidDataException("Unexpected Ben upgrade gameplay entry.");
                    row.Code=replacement.Code;
                }
            }
            return Pack(rows);
        }
        static byte[] UpgradeBenScreen(byte[] patched) {
            var rows=Parse(patched);
            var wrapper=ReadBenProgram("CosmicBenUpgradeMenu.bin");
            var stock=rows.Find(r=>r.Id==0x53573a0e);
            uint renamed=Crc("CosmicOriginalUpgradeSelectTick");
            if(stock==null || stock.Args!=2 || rows.Exists(r=>r.Id==renamed) ||
               wrapper.Count!=1 || wrapper[0].Id!=stock.Id || wrapper[0].Args!=stock.Args)
                throw new InvalidDataException("Unexpected Upgrade Forms input handler.");
            stock.Id=renamed;
            rows.Add(wrapper[0]);
            return Pack(rows);
        }
#endif
        public static byte[] Transform(string file,byte[] original,string fourArmsBundle) {
            return TransformForms(file,original,fourArmsBundle,true);
        }
        static byte[] TransformForms(string file,byte[] original,string fourArmsBundle,bool benUpgrades) {
#if COSMIC_BEN_UPGRADES
            if(benUpgrades && file=="globals.ds")original=UpgradeBenGlobals(original);
#endif
            var imported=ImportedForms(Path.GetDirectoryName(fourArmsBundle));
            var wheelImports=imported.FindAll(form=>form.OnWheel);
#if COSMIC_HERO_TIME
            // Private candidate only. Compose at original VM boundaries before
            // the independently verified All Aliens relocation.
            if(file=="globals.ds") {
                var heroRows=Parse(original);int heroHooks=0;
                foreach(var row in heroRows) {
#if COSMIC_DISCORD_PRESENCE
                    if(row.Id==Crc("global_mission_unload"))row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{0,Hook("CosmicPresence_menus")}});
#endif
#if COSMIC_ULTIMATE_VOICES
                    // Mark existing calls only when Hero Time owns the request.
                    if(row.Id==0xd322606e || row.Id==0xd12b0644 || row.Id==0x29a1fb23) {
                        int boundary=row.Id==0x29a1fb23?89:84;
                        if(Read(row.Code,(boundary-4)*4)!=0x00000617 || Read(row.Code,(boundary-3)*4)!=Crc("playvo") || Read(row.Code,(boundary-2)*4)!=0x04090020)
                            throw new InvalidDataException("Unexpected original Ultimate voice call.");
                        row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{boundary,Hook("CosmicHeroObserveVoice")}});
                    }
#endif
                    if(row.Id==Crc("switch_form_update")){row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{34,Hook("CosmicHeroUpdate","CosmicUltimateHudUpdate")}});heroHooks++;}
                    if(row.Id==Crc("destroy_form_switching")){row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{0,Hook("CosmicUltimateHudReset","CosmicHeroUnload")}});heroHooks++;}
                    if(row.Id==0xaac6a726){row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{87,Hook("CosmicHeroLoad")}});heroHooks++;}
                }
                if(heroHooks!=3)throw new InvalidDataException("Original Hero Time lifecycle missing.");
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("CosmicHeroTime.bin")) {
                    if(stream==null)throw new IOException("Private Hero Time program missing.");
                    using(var memory=new MemoryStream()){stream.CopyTo(memory);heroRows.AddRange(Parse(memory.ToArray()));}
                }
                original=Pack(heroRows);
            }
#endif
            var rows=Parse(original);int patched=0;
            if(file=="globals.ds") {
                foreach(var row in rows) if(row.Id==0x5b258dcdU) {
                    row.Code=File.ReadAllBytes(Path.Combine(fourArmsBundle,"four-arms-upgrade-init.bin"));
                    if(imported.Count>0) {
                        // Imported forms add their upgrade levels after the table is built.
                        var tokens=Tokens(row.Code);int end=tokens[tokens.Count-1];
                        if(Read(row.Code,end*4)!=0x21)throw new InvalidDataException("Unexpected upgrade table initializer.");
                        var names=new List<string>();
                        foreach(var form in imported)names.Add("Cosmic_"+form.Name+"_upgrades");
                        row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{end,Hook(names.ToArray())}});
                    }
                }
                foreach(var r in rows) {
                    if(r.Id==Crc("switch_form_update")){
                        int gate=-1;
                        foreach(int token in Tokens(r.Code)) {
                            if((token+6)*4>r.Code.Length || Read(r.Code,token*4)!=0x00040317 ||
                               Read(r.Code,(token+1)*4)!=0x39a39c8c || Read(r.Code,(token+4)*4)!=0x05041b13 ||
                               Read(r.Code,(token+5)*4)!=0x0006050f)continue;
                            if(gate!=-1)throw new InvalidDataException("Ambiguous normal-alien wheel gate.");
                            gate=token+6;
                        }
                        if(gate<0)throw new InvalidDataException("Unexpected normal-alien wheel gate.");
                        var fourArmsWheel=new Injection();
                        // The stock normal-form limit excludes the probe ID.
                        // OR in only Four Arms and retain subsequent wheel gates.
                        fourArmsWheel.Add(0x00000403,0x41980000,0x05041b10,0x06050615);
                        foreach(var form in wheelImports)fourArmsWheel.Add(0x00000403,FloatWord(form.Id),0x05041b10,0x06050615);
                        var update=Hook("CosmicAlienUpdate");
#if COSMIC_BEN_UPGRADES
                        if(benUpgrades) {
                            var guarded=Hook("CosmicNormalTransformUpdate");
                            guarded.Branch(3,6,true);
                            guarded.Add(0x21);
                            guarded.Add(update.Words.ToArray());
                            update=guarded;
                        }
#endif
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{
                            {34,update},{gate,fourArmsWheel}});
                        patched++;
                    }
                    if(r.Id==Crc("destroy_form_switching")){r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{0,Hook("CosmicAlienUnload")}});patched++;}
                    // Mission preload snapshots the four active hotkeys into
                    // another game-owned table. Keep temporary pages out of it.
                    if(r.Id==0xa67003d2){r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{0,Hook("CosmicAlienRestore")}});patched++;}
#if COSMIC_PRELOAD_ALIENS
                    if(r.Id==0xaac6a726){r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{87,Hook("CosmicAlienLoad")}});patched++;}
#endif
                    if(r.Id==0xf904f249U) {
                        // DrawX (HUD combo hit counter): stock gate checks gCurrentCharacter <= 11 || == Ben(17).
                        // OR in Four Arms (19) and every normal imported wheel alien (20..23).
                        int drawGate=-1;
                        foreach(int token in Tokens(r.Code)) {
                            if((token+6)*4>r.Code.Length || Read(r.Code,token*4)!=0x00010017 ||
                               Read(r.Code,(token+1)*4)!=0x39a39c8c || Read(r.Code,(token+4)*4)!=0x02010813 ||
                               Read(r.Code,(token+5)*4)!=0x0003020f)continue;
                            drawGate=token+6;
                        }
                        if(drawGate<0)throw new InvalidDataException("Unexpected DrawX normal-alien gate.");
                        var drawOr=new Injection();
                        drawOr.Add(0x00000103,0x41980000,0x02010810,0x03020315);
                        foreach(var form in wheelImports)drawOr.Add(0x00000103,FloatWord(form.Id),0x02010810,0x03020315);
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{drawGate,drawOr}});
                    }
                    if(r.Id==0x1d205945U) {
                        // OnPlayerHit (combo XP bar extension, combo XP & callouts): same <= 11 gate at two sites.
                        var hitGates=new Dictionary<int,Injection>();
                        foreach(int token in Tokens(r.Code)) {
                            if((token+6)*4>r.Code.Length || Read(r.Code,token*4)!=0x00060517 ||
                               Read(r.Code,(token+1)*4)!=0x39a39c8c || Read(r.Code,(token+4)*4)!=0x07060e13 ||
                               Read(r.Code,(token+5)*4)!=0x0008070f)continue;
                            var hitOr=new Injection();
                            hitOr.Add(0x00000603,0x41980000,0x07060e10,0x08070815);
                            foreach(var form in wheelImports)hitOr.Add(0x00000603,FloatWord(form.Id),0x07060e10,0x08070815);
                            hitGates[token+6]=hitOr;
                        }
                        if(hitGates.Count!=2)throw new InvalidDataException("Unexpected OnPlayerHit normal-alien gates.");
                        r.Code=Relocate(r.Code,hitGates);
                    }
                }
                using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("CosmicAllAliens.bin")) {
                    if(stream==null)throw new IOException("The launcher is missing its All Aliens program.");
                    using(var memory=new MemoryStream()){stream.CopyTo(memory);rows.AddRange(Parse(memory.ToArray()));}
                }
#if COSMIC_PRELOAD_ALIENS
                if(patched!=4)throw new InvalidDataException("Original form preload lifecycle missing.");
#else
                if(patched!=3)throw new InvalidDataException("Original form lifecycle missing.");
#endif
            }else if(file=="gld_xbx.ds") {
                rows=Parse(File.ReadAllBytes(Path.Combine(fourArmsBundle,"four-arms-registration.bin")));
                if(imported.Count>0) {
                    foreach(var row in rows) {
                        if(row.Id==0xe1003dc4U) {
                            // Form ID table: add name -> ID entries before it is returned.
                            var tokens=Tokens(row.Code);int tail=tokens[tokens.Count-3];
                            if(Read(row.Code,tail*4)!=0x00000107 || Read(row.Code,tail*4+4)!=0x6e819790)
                                throw new InvalidDataException("Unexpected form ID table.");
                            var entries=new Injection();
                            foreach(var form in imported)entries.Add(0x00000107,0x6e819790,0x00000203,FloatWord(form.Id),0x00020119,Crc(form.Name));
                            row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{tail,entries}});
                        }
                        if(row.Id==0x0fa12932U) {
                            // Platform upgrade setup: add each imported form's upgrade costs.
                            var tokens=Tokens(row.Code);int end=tokens[tokens.Count-1];
                            if(Read(row.Code,end*4)!=0x21)throw new InvalidDataException("Unexpected upgrade cost setup.");
                            var names=new List<string>();
                            foreach(var form in imported)names.Add("Cosmic_"+form.Name+"_costs");
                            row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{end,Hook(names.ToArray())}});
                        }
                        if(row.Id==0x4b5b4447U) {
                            // Platform form registration: register each imported form last.
                            var tokens=Tokens(row.Code);int end=tokens[tokens.Count-1];
                            if(Read(row.Code,end*4)!=0x21)throw new InvalidDataException("Unexpected form registration.");
                            var names=new List<string>();
                            foreach(var form in imported){names.Add("Cosmic_"+form.Name+"_register");names.Add("Cosmic_"+form.Name+"_upgrades");}
                            row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{end,Hook(names.ToArray())}});
                        }
                    }
                    foreach(var form in imported)rows.AddRange(Parse(File.ReadAllBytes(Path.Combine(form.Folder,"forms.bin"))));
                }
#if COSMIC_BEN_UPGRADES
                if(benUpgrades)foreach(var row in rows)if(row.Id==Crc("CosmicUltimateWayBigTick")) {
                    if(row.Code.Length!=620 || Read(row.Code,99*4)!=0x00001d07 || Read(row.Code,154*4)!=0x21)
                        throw new InvalidDataException("Unexpected Way Big transformation entry.");
                    var gate=new Injection();
                    gate.Add(0x00280206,0x00001e07,Crc("CosmicWayBigTapGate"),0x01281e20,10);
                    gate.Branch(10,154);
                    row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{15,Hook("CosmicUltimateTapCancel")},{99,gate}});
                }
#endif
                foreach(var r in rows)if(r.Id==0x66960347) {
                    if(r.Code.Length!=230*4)throw new InvalidDataException("Unexpected form input handler.");
#if COSMIC_BEN_UPGRADES
                    if(benUpgrades)foreach(int at in new[]{68,111,154,197})
                        ReplaceWord(r.Code,at,0x577e126c,Crc("CosmicNormalTransformRequest"));
#endif
                    var hooks=new Dictionary<int,Injection>();
                    foreach(int p in new int[]{55,98,141,184}){
                        var i=new Injection();i.Branch(4,207);
#if COSMIC_DISABLE_RATH
                        // Also guard old profiles/cheats: Rath must not reach
                        // the native transform even if already in a saved slot.
                        i.Add(0x00000807,0xe1003dc4,0x000b0820,8,
                            0x00090817,Crc("Rath"),0x05090411);
                        i.Branch(5,207);
#endif
                        hooks.Add(p,i);
                    }
                    r.Code=Relocate(r.Code,hooks);patched++;
                }
                if(patched!=1)throw new InvalidDataException("Original form input missing.");
#if COSMIC_HERO_TIME
                foreach(var row in rows)if(row.Id==0x66960347) {
                    int tail=-1;
                    foreach(int token in Tokens(row.Code))if(Read(row.Code,token*4)==0x00030017 && Read(row.Code,token*4+4)==0xa95fe03f) {
                        if(tail!=-1)throw new InvalidDataException("Ambiguous form input tail.");tail=token;
                    }
                    if(tail<0)throw new InvalidDataException("Original input history update missing.");
                    var guard=new Injection();guard.Add(0x00001b07,Crc("cosmic_hero_phase"));
                    guard.Branch(27,7,true); // nil: ordinary game behavior
                    guard.Add(0x00001c03,0,0x1d1c1b10);
                    guard.Branch(29,tail); // owned cycle: preserve input history only
                    row.Code=Relocate(row.Code,new Dictionary<int,Injection>{{0,guard}});
                }
#endif
            }else if(file=="circdisp.ds") {
                byte[] blank=null;
                foreach(var r in rows) {
                    if(r.Id==0xf5fbffb9U) {
                        // Twelve roster ordinals (eleven stock aliens and Four Arms), then one per
                        // alien imported from Vilgax Attacks, in form ID order.
                        uint total=CosmicFloat(12+wheelImports.Count);
                        ReplaceWord(r.Code,36,0x00111017,0x00001103);
                        ReplaceWord(r.Code,37,0x39a39c8c,total);
                        ReplaceWord(r.Code,105,0x00111017,0x00001103);
                        ReplaceWord(r.Code,106,0x39a39c8c,total);
                        // Translate the roster ordinals past the stock ones to their form IDs.
                        var id=new Injection();
                        id.Add(0x00290506);
                        var ordinalForms=new List<KeyValuePair<int,int>>{new KeyValuePair<int,int>(12,19)};
                        var importedSorted=new List<ImportedForm>(wheelImports);
                        importedSorted.Sort((a,b)=>a.Id.CompareTo(b.Id));
                        for(int k=0;k<importedSorted.Count;k++)ordinalForms.Add(new KeyValuePair<int,int>(13+k,importedSorted[k].Id));
                        foreach(var pair in ordinalForms) {
                            id.Add(0x00002a03,CosmicFloat(pair.Key),0x2b2a0510);
                            id.Branch(43,id.Words.Count+3,true);
                            id.Add(0x00002903,CosmicFloat(pair.Value));
                        }
                        ReplaceWord(r.Code,48,0x11100511,0x11102911);
                        ReplaceWord(r.Code,54,0x13120511,0x13122911);
                        ReplaceWord(r.Code,61,0x16150511,0x16152911);
                        ReplaceWord(r.Code,68,0x19180511,0x19182911);
                        ReplaceWord(r.Code,70,0x1b000510,0x1b002910);
                        ReplaceWord(r.Code,73,0x10000510,0x10002910);
                        ReplaceWord(r.Code,79,0x05041d1a,0x29041d1a);
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{43,id},{253,RosterUnlockOfListed(12,19)}});
                    } else if(r.Id==0xaacc3adeU) {
                        // Keep the wheel geometry indexed by its ordinal.
                        // The icon, callback and upgrade tables use the real ID.
                        ReplaceWord(r.Code,67,0x00080717,0x00000803);
                        ReplaceWord(r.Code,68,0x39a39c8c,0x41400000);
                        ReplaceWord(r.Code,82,0x00080717,0x00000803);
                        ReplaceWord(r.Code,83,0x39a39c8c,0x41400000);
                        var form=new Injection();
                        form.Add(0x00002a03,0x41400000,0x2b2a0410);
                        form.Branch(43,8,true);
                        form.Add(0x00000403,0x41980000,0x00040319,0x0b8e8b12);
                        var unlocked=new Injection();
                        IfFourArms(unlocked,4,ReadFourArmsUnlock(10));
                        // Rath, Four Arms and the Alien Force aliens also need their purchased tier (stock slots always pass).
                        unlocked.Add(RosterUnlockCheck(4,41).Words.ToArray());
                        int bought=unlocked.Words.Count;
                        unlocked.Branch(41,bought+2,true);
                        unlocked.Jump(bought+3,true);
                        unlocked.Add(0x00000a02);
                        var ordinal=new Injection();
                        ordinal.Add(0x00290406);
                        IfFourArms(ordinal,4,0x00000403,0x41400000);
                        ReplaceWord(r.Code,353,0x07150410,0x07152910);
                        var edits=new Dictionary<int,Injection>{{224,form},{234,unlocked},{347,ordinal}};
                        foreach(int site in new int[]{427,462,497,673}) {
                            if(Read(r.Code,site*4)!=0x0f181520 ||
                               Read(r.Code,(site-1)*4)!=0x400e9400)
                                throw new InvalidDataException("Unexpected upgrade text renderer.");
                            edits.Add(site,AlbedoUpgradeText());
                        }
                        r.Code=Relocate(r.Code,edits);
                    } else if(r.Id==0xd8f41cc2U) {
                        if(Read(r.Code,157*4)!=0x00000e07 || Read(r.Code,158*4)!=0xe10c58e3 ||
                           Read(r.Code,159*4)!=0x080e0718 || Read(r.Code,74*4)!=0x000e0219 ||
                           Read(r.Code,75*4)!=0x251d339d)
                            throw new InvalidDataException("Unexpected upgrade hover widget lookup.");
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{
                            {74,UpgradeWheelOrdinal(14)},{159,UpgradeWheelOrdinal(14)}});
                    } else if(r.Id==0xe5e99c9cU) {
                        if(Read(r.Code,43*4)!=0x00000908 || Read(r.Code,44*4)!=0xe10c58e3)
                            throw new InvalidDataException("Unexpected upgrade wheel hover callback.");
                        var form=new Injection();
                        form.Add(0x00002a03,0x41400000,0x2b2a0910);
                        form.Branch(43,6,true);
                        form.Add(0x00000903,0x41980000);
                        var compare=new Injection();
                        compare.Add(0x00290606,0x00002a03,0x41400000,0x2b2a0610);
                        compare.Branch(43,7,true);
                        compare.Add(0x00002903,0x41980000);
                        ReplaceWord(r.Code,67,0x09100611,0x09102911);
                        if(Read(r.Code,192*4)!=0x00001007 || Read(r.Code,193*4)!=0xe10c58e3 ||
                           Read(r.Code,194*4)!=0x0a100918 || Read(r.Code,116*4)!=0x00100019 ||
                           Read(r.Code,117*4)!=0x251d339d)
                            throw new InvalidDataException("Unexpected upgrade stick widget lookup.");
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{
                            {43,form},{67,compare},{116,UpgradeWheelOrdinal(16)},{194,UpgradeWheelOrdinal(16)}});
                    } else if(r.Id==0x53573a0eU) {
                        if(Read(r.Code,68*4)!=0x00000907)throw new InvalidDataException("Unexpected upgrade select callback.");
                        var unlocked=new Injection();
                        unlocked.Add(0x00002907,0xe10c58e3,0x00002a03,0x41980000,0x2b2a2910);
                        unlocked.Branch(43,14,true);
                        unlocked.Add(ReadFourArmsUnlock(41));
                        unlocked.Branch(41,67);
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{68,unlocked}});
                    } else if(r.Id==0x446b6216U) {
                        if(Read(r.Code,335*4)!=0x09080514)throw new InvalidDataException("Unexpected upgrade exit check.");
                        var form=new Injection();
                        IfFourArms(form,11,0x00010802);
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{335,form}});
                    } else if(r.Id==0x80def930U) {
                        ReplaceWord(r.Code,4,0x000a0917,0x00000a03);
                        ReplaceWord(r.Code,5,0x39a39c8c,CosmicFloat(12+wheelImports.Count));
                        // After table[position] has been read into register 10 (form ID).
                        var allowed=RosterUnlockCheck(10,13);
                        allowed.Branch(13,162);
                        r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{104,allowed}});
                    }
                }
                // The progression profile shares the same saved-tier gate as the
                // gameplay wheel. Other bridge profiles retain their roster rules.
                byte[] rosterUnlock=Bytes(new uint[]{0x00010802,0x00000822,0x21});
#if COSMIC_BEN_UPGRADES
                if(benUpgrades)rosterUnlock=Bytes(new uint[]{
                    0x00280006,0x00001e07,Crc("CosmicRosterAllows"),0x01281e20,8,0x822,0x21});
#endif
                rows.Add(new Record{Id=Crc("CosmicRosterUnlocked"),Args=1,Code=rosterUnlock});
                foreach(var r in rows)if(r.Id==0x8f436ad3) {
                    if(r.Code.Length!=769*4)throw new InvalidDataException("Unexpected form HUD.");
                    if(Read(r.Code,49*4)!=0x00181f06 || Read(r.Code,635*4)!=0x00181f06)
                        throw new InvalidDataException("Original HUD icon capture missing.");
                    using(var s=new MemoryStream()) {
                        Word(s,0x00180006);Word(s,0x001d0106);
                        // Original blank portrait creation/position/animation.
                        s.Write(r.Code,227*4,(340-227)*4);
                        // The original placeholder texture is Ben, not an
                        // empty portrait. Hide the whole unused item through
                        // the original SetAlpha routine; the normal HUD path
                        // restores alpha when this slot has a form again.
                        foreach(uint w in new uint[]{0x00301806,0x00003103,0,
                            0x00002d07,0x41871bc9,0x02302d20,31,0x21})Word(s,w);
                        blank=s.ToArray();
                    }
                    // Both guards reuse register 31. Capture the returned icon
                    // into register 24 first; otherwise the guard's hotkey
                    // lookup would become the icon argument to a95e2870.
                    r.Code=Relocate(r.Code,new Dictionary<int,Injection>{{50,EmptySlotGuard(340)},{636,EmptySlotGuard(758)}});patched++;
                }
                if(patched!=1)throw new InvalidDataException("Original form HUD missing.");
                rows.Add(new Record{Id=Crc("CosmicEmptyAlienIcon"),Args=2,Code=blank});
            }else throw new ArgumentException("Unsupported script file.");
            return Pack(rows);
        }
        public static void Ensure(string game) {
#if COSMIC_ALIEN_STREAMS
            AlienAnimationStreams.Ensure(game);
#endif
            string scripts=Path.Combine(game,"global","scripts");
#if COSMIC_HERO_TIME
            EnsureUltimateBalance(scripts);
#endif
            EnsureImportedRecords(game);
            string[] names={"globals.ds","gld_xbx.ds","circdisp.ds"};
            string[] hashes={"5bf03a8d2ce2cd8c26176139cd57aea63a15af5e6405a6449e265375ea7103c2",
                "4c090a5b10488ddccd742adf25bc606d2a3cf3c94d5f5ae14f6df60948f09256",
                "2748e4bc8810f9af390f92999acdedbc7ee3b4d4dcbe833606f41c61b36bb576"};
            var replacements=new Dictionary<string,byte[]>();var originals=new Dictionary<string,byte[]>();
            for(int i=0;i<names.Length;i++) {
                string path=Path.Combine(scripts,names[i]),backup=path+".cosmic-original";
                byte[] original=File.ReadAllBytes(File.Exists(backup)?backup:path);
                if(Hash(original)!=hashes[i])throw new InvalidDataException("Unsupported original form script: "+names[i]);
                byte[] updated=Transform(names[i],original,Path.Combine(Path.GetDirectoryName(game),"four-arms")),current=File.ReadAllBytes(path);
                byte[] previous=updated;
                if(names[i]=="circdisp.ds") {
                    updated=CircularWheelMouseHooks(updated);
#if COSMIC_BEN_UPGRADES
                    previous=updated;
                    updated=UpgradeBenScreen(updated);
#endif
                }
#if COSMIC_NATIVE_SETTINGS
                if(names[i]=="globals.ds")updated=SyncLauncherGameplay(updated,true);
#endif
                if(Hash(current)==Hash(updated))continue;
                // Installs from before an imported form was added.
                bool earlier=false;
#if COSMIC_BEN_UPGRADES
                if(names[i]=="globals.ds") {
                    byte[] prior=TransformForms(names[i],original,Path.Combine(Path.GetDirectoryName(game),"four-arms"),false);
#if COSMIC_NATIVE_SETTINGS
                    prior=SyncLauncherGameplay(prior,true);
#endif
                    earlier=Hash(current)==Hash(prior) || EarlierHeroTime(current,prior);
                }
                if(names[i]=="circdisp.ds") {
                    byte[] prior=TransformForms(names[i],original,Path.Combine(Path.GetDirectoryName(game),"four-arms"),false);
                    prior=CircularWheelMouseHooks(prior);
                    earlier=Hash(current)==Hash(prior);
                }
#endif
                int importedCount=ImportedForms(Path.GetDirectoryName(game)).Count;
                try {
                  for(int limit=0;limit<importedCount && !earlier;limit++) {
                    ImportedLimit=limit;
                    byte[] legacy=Transform(names[i],original,Path.Combine(Path.GetDirectoryName(game),"four-arms"));
                    earlier=Hash(current)==Hash(legacy);
                    if(names[i]=="circdisp.ds")legacy=CircularWheelMouseHooks(legacy);
#if COSMIC_NATIVE_SETTINGS
                    if(names[i]=="globals.ds")legacy=SyncLauncherGameplay(legacy,true);
#endif
                    earlier=earlier || Hash(current)==Hash(legacy)
#if COSMIC_HERO_TIME
                        || (names[i]=="globals.ds" && EarlierHeroTime(current,legacy))
#endif
                        ;
                  }
                } finally {ImportedLimit=int.MaxValue;}
                earlier=earlier || (names[i]=="gld_xbx.ds" && EarlierImport(current,updated,ImportedForms(Path.GetDirectoryName(game))));
                if(Hash(current)!=hashes[i] && Hash(current)!=Hash(previous) && !earlier
#if COSMIC_ULTIMATE_VOICES
                    && !(names[i]=="globals.ds" && Hash(current)=="1c99d65b77ad414fc64fa2c890d458d0870753ec338258ecedf21bfbff00ca55")
#endif
#if COSMIC_DISCORD_PRESENCE
                    && !(names[i]=="globals.ds" && Hash(current)=="60490e513f99dd2ecdfaa27c02ef9c98ba0f8f3b0574e0d3436a9458bbc82e36")
                    && !(names[i]=="globals.ds" && Hash(current)=="e14dc88268fd637c156f532eecd58588131c30aa6732317145c05f6c486f2b4a")
#endif
#if COSMIC_HERO_TIME
                    && !(names[i]=="globals.ds" && EarlierHeroTime(current,updated))
#endif
                    && !(names[i]=="globals.ds" && Hash(current)=="b53910abdbba794b17b3b626ceb1c196d6825831beae05b4f2c1975f0f1bd9fa")
                )throw new IOException("Another version modified "+names[i]+". Import into a fresh folder.");
                replacements[path]=updated;originals[path]=original;
            }
            foreach(var item in replacements) {
                string path=item.Key,backup=path+".cosmic-original",temporary=path+".cosmic-new";
                if(!File.Exists(backup))File.WriteAllBytes(backup,originals[path]);
                File.WriteAllBytes(temporary,item.Value);
                // Replace the directory entry: never modify a hard-linked ISO
                // extraction file in place. Interrupted installs are resumable.
                File.Replace(temporary,path,null);
            }
        }
    }

    // Private candidate. Existing clips keep priority; only user-owned records
    // are converted locally. No animation data is embedded in this program.
    internal static class AlienAnimationStreams {
        sealed class Entry {public uint Key;public byte[] Data;}
        static uint U(byte[] b,int p) {
            if(p<0||p>b.Length-4)throw new InvalidDataException("Truncated animation archive.");
            return ((uint)b[p]<<24)|((uint)b[p+1]<<16)|((uint)b[p+2]<<8)|b[p+3];
        }
        static int I(byte[] b,int p){return checked((int)U(b,p));}
        static void Put(byte[] b,int p,uint v){b[p]=(byte)(v>>24);b[p+1]=(byte)(v>>16);b[p+2]=(byte)(v>>8);b[p+3]=(byte)v;}
        static void Word(Stream s,uint v){byte[] b=new byte[4];Put(b,0,v);s.Write(b,0,4);}
        static List<Entry> Parse(byte[] b) {
            if(U(b,0)!=0x76617073||U(b,4)!=0x00010003)throw new InvalidDataException("Unsupported animation archive.");
            int n=I(b,36),at=checked(32+I(b,44)),data=I(b,28);
            if(n!=I(b,8)||I(b,48)!=12||n>100000||checked(at+n*12)>data||data>b.Length)
                throw new InvalidDataException("Invalid animation index.");
            var rows=new List<Entry>();
            for(int j=0;j<n;j++) {
                int p=checked(at+j*12),size=I(b,p+4),offset=checked(data+I(b,p+8));
                if(offset>b.Length-size)throw new InvalidDataException("Invalid animation record.");
                byte[] value=new byte[size];Buffer.BlockCopy(b,offset,value,0,size);
                rows.Add(new Entry{Key=U(b,p),Data=value});
            }
            return rows;
        }
        static float Float(byte[] b,int p){return BitConverter.ToSingle(BitConverter.GetBytes(U(b,p)),0);}
        static void PutFloat(byte[] b,int p,float value){Put(b,p,BitConverter.ToUInt32(BitConverter.GetBytes(value),0));}
        static void TimeRange(byte[] clip,List<Entry> channels,byte[] target) {
            // Match the game's resident initializer 0x8219ED50. Streamed loading
            // relocates channels but does not calculate these two fields.
            float first=10000000.0f,last=-10000000.0f;int bones=I(clip,72);
            if(bones<0 || checked(216+bones*12)>clip.Length)throw new InvalidDataException("Invalid timed animation bone count.");
            for(int at=216;at<216+bones*12;at+=4) {
                uint index=U(clip,at);if(index==0xffffffff)continue;
                if(index>=channels.Count)throw new InvalidDataException("Invalid timed animation channel.");
                byte[] ch=channels[(int)index].Data;
                if(ch.Length<8)throw new InvalidDataException("Truncated animation timing header.");
                int keys=(ch[4]<<8)|ch[5],stride=ch[1]*4;
                if(keys==0 || stride==0)throw new InvalidDataException("Invalid animation timing stride.");
                int a=ch[0]==16?15:8,b=checked(a+(keys-1)*stride);
                if(b>ch.Length-(ch[0]==16?1:4))throw new InvalidDataException("Animation timing outside channel.");
                float lo=ch[0]==16?ch[a]*160.0f:Float(ch,a),hi=ch[0]==16?ch[b]*160.0f:Float(ch,b);
                if(Single.IsNaN(lo)||Single.IsInfinity(lo)||Single.IsNaN(hi)||Single.IsInfinity(hi))throw new InvalidDataException("Non-finite animation time.");
                first=Math.Min(first,lo);last=Math.Max(last,hi);
            }
            PutFloat(target,64,first);PutFloat(target,68,last);
        }
        static byte[] ConvertClip(byte[] clip,List<Entry> channels,bool reconstructTiming) {
            int bones=I(clip,76);
            if(clip.Length!=checked(216+bones*12))throw new InvalidDataException("Unsupported resident animation layout.");
            using(var output=new MemoryStream()) {
                byte[] header=(byte[])clip.Clone();if(reconstructTiming)TimeRange(clip,channels,header);
                output.Write(header,0,header.Length);var offsets=new Dictionary<uint,uint>();
                for(int position=80;position<clip.Length;position=position==80?216:position+4) {
                    uint index=U(clip,position);if(index==0xffffffff)continue;
                    if(index>=channels.Count)throw new InvalidDataException("Invalid animation channel index.");
                    uint offset;
                    if(!offsets.TryGetValue(index,out offset)) {
                        output.Position=output.Length;while((output.Length&3)!=0)output.WriteByte(0);
                        offset=checked((uint)output.Length);offsets[index]=offset;
                        byte[] value=channels[(int)index].Data;output.Write(value,0,value.Length);
                    }
                    output.Position=position;Word(output,offset);
                }
                return output.ToArray();
            }
        }
        internal static byte[] Merge(byte[] original,IEnumerable<byte[]> archives,bool reconstructTiming=true) {
            if(U(original,20)!=13)throw new InvalidDataException("Expected a streamed animation bank.");
            var rows=new Dictionary<uint,byte[]>();
            foreach(var row in Parse(original))if(!rows.ContainsKey(row.Key))rows.Add(row.Key,row.Data);
            foreach(byte[] archive in archives) {
                byte[] clips=null,channelBank=null;
                foreach(var part in Parse(archive)){if(part.Key==13)clips=part.Data;if(part.Key==9)channelBank=part.Data;}
                if(clips==null)continue;if(channelBank==null)throw new InvalidDataException("Animation channels missing.");
                var channels=Parse(channelBank);
                foreach(var row in Parse(clips))if(!rows.ContainsKey(row.Key))rows.Add(row.Key,ConvertClip(row.Data,channels,reconstructTiming));
            }
            int alignment=1<<((original[12]<<8)|original[13]);
            if(alignment<16||alignment>65536)throw new InvalidDataException("Invalid animation alignment.");
            int count=rows.Count,buckets=(count+3)/4*4;var keys=new List<uint>(rows.Keys);
            keys.Sort(delegate(uint a,uint b){int c=(a%(uint)buckets).CompareTo(b%(uint)buckets);return c!=0?c:a.CompareTo(b);});
            using(var dictionary=new MemoryStream())using(var payload=new MemoryStream()) {
                byte[] header=new byte[32];Buffer.BlockCopy(original,32,header,0,32);
                Put(header,0,(uint)buckets);Put(header,4,(uint)count);Put(header,8,32);
                Put(header,12,(uint)(32+buckets*4));Put(header,16,12);dictionary.Write(header,0,32);
                int cursor=0;
                for(uint bucket=0;bucket<buckets;bucket++){while(cursor<count&&keys[cursor]%(uint)buckets<bucket)cursor++;Word(dictionary,(uint)cursor);}
                foreach(uint key in keys) {
                    while(payload.Length%alignment!=0)payload.WriteByte(0);
                    Word(dictionary,key);Word(dictionary,(uint)rows[key].Length);Word(dictionary,(uint)payload.Length);
                    payload.Write(rows[key],0,rows[key].Length);
                }
                int data=checked(((32+(int)dictionary.Length+alignment-1)/alignment)*alignment);
                byte[] result=new byte[checked(data+(int)payload.Length)];Buffer.BlockCopy(original,0,result,0,32);
                Put(result,8,(uint)count);Put(result,16,(uint)payload.Length);Put(result,28,(uint)data);
                Buffer.BlockCopy(dictionary.ToArray(),0,result,32,(int)dictionary.Length);
                Buffer.BlockCopy(payload.ToArray(),0,result,data,(int)payload.Length);Parse(result);return result;
            }
        }
        // An earlier import's bank: identical apart from the imported aliens' own clips.
        static bool SameExceptClips(byte[] current,byte[] updated,HashSet<uint> clips) {
            if(clips.Count==0)return false;
            var rows=new Dictionary<uint,byte[]>();
            try{foreach(var row in Parse(current))if(!rows.ContainsKey(row.Key))rows.Add(row.Key,row.Data);}
            catch(InvalidDataException){return false;}
            var expected=Parse(updated);int count=0;
            foreach(var row in expected) {
                byte[] data;
                if(!rows.TryGetValue(row.Key,out data)){if(clips.Contains(row.Key))continue;return false;}
                count++;
                if(clips.Contains(row.Key))continue;
                if(data.Length!=row.Data.Length)return false;
                for(int i=0;i<data.Length;i++)if(data[i]!=row.Data[i])return false;
            }
            return count==rows.Count;
        }
        internal static void Ensure(string game) {
            string[] forms={"ad","af","bc","ec","hm","nr","ra","sf","sm","ts","wh"};
            var archives=new List<byte[]>();foreach(string form in forms)archives.Add(File.ReadAllBytes(Path.Combine(game,"global","g_"+form+".xbx")));
            var ordinaryArchives=new List<byte[]>(archives);
            // Scripted Ultimate transformations still use the same resource
            // lookup while All Aliens has replaced the current loadout.
            foreach(string form in new[]{"ubc","uec","uhm","usf","usm"})
                archives.Add(File.ReadAllBytes(Path.Combine(game,"global","g_"+form+".xbx")));
            var ultimateArchives=new List<byte[]>(archives);
            // Common player transitions live outside the g_* character banks.
            archives.Add(File.ReadAllBytes(Path.Combine(game,"global","a_plyr.xbx")));
            foreach(string level in Directory.GetDirectories(game,"l_*")) {
            // Camera/mission activation can request an NPC animation through the
            // same streamed-resource path as an additional player form. Include
            // this level's own resident clips too; never replace existing clips.
            var levelArchives=new List<byte[]>(archives);
            var baselineLevelArchives=new List<byte[]>(archives);
            levelArchives.Add(File.ReadAllBytes(Path.Combine(game,"global","g_fa.xbx")));
            // Aliens imported from Vilgax Attacks stream their clips the same way.
            var fourArmsLevelArchives=new List<byte[]>(levelArchives);
            var importedClips=new HashSet<uint>();
#if COSMIC_BEN_UPGRADES
            importedClips.Add(0x7eefec3a); // Optional imported Ben transformation.
            // Approved normal-form chest taps, including the Final Battle resident.
            foreach(uint clip in new uint[]{0x634dc7b3,0x5da9d5a1,0x315b94f9,0x7e1a023e,0xca7b0c29,0x100603e9,0xd710a7bc})importedClips.Add(clip);
            // Interact clips of the five stock Ultimates (tools/interact/install_interact_clips.py): in, loop and out of each.
            foreach(uint clip in new uint[]{0x993b3802,0xc78840a3,0xbea7d72e,0x846cfd8f,0xdadf852e,0xa3f012a3,0xa7df2a10,0xf96c52b1,0x8043c53c,
                                            0xcb2d6b48,0x959e13e9,0xecb18464,0x300df398,0x6ebe8b39,0x17911cb4})importedClips.Add(clip);
#endif
            foreach(var form in AllAliensPatch.ImportedForms(Path.GetDirectoryName(game)))
                foreach(string package in Directory.GetFiles(form.Folder,"g_*.xbx")) {
                    // Ultimate Way Big (form 25) lives with its level: its package is installed in l_tokd, not in global.
                    string packagePath=Path.Combine(game,form.Id==25?"l_tokd":"global",Path.GetFileName(package));
                    if(!File.Exists(packagePath))continue;
                    byte[] bytes=File.ReadAllBytes(packagePath);
                    levelArchives.Add(bytes);
                    foreach(var part in Parse(bytes))if(part.Key==13)foreach(var clip in Parse(part.Data))importedClips.Add(clip.Key);
                }
            var previousLevelArchives=new List<byte[]>(ordinaryArchives);
            var previousUltimateLevelArchives=new List<byte[]>(ultimateArchives);
            string[] residents=Directory.GetFiles(level,"g_*.xbx");Array.Sort(residents,StringComparer.Ordinal);
            foreach(string resident in residents) {
                byte[] bytes=File.ReadAllBytes(resident);levelArchives.Add(bytes);baselineLevelArchives.Add(bytes);previousLevelArchives.Add(bytes);previousUltimateLevelArchives.Add(bytes);fourArmsLevelArchives.Add(bytes);
            }
            foreach(string path in Directory.GetFiles(level,"a_*_s.xbx")) {
                string backup=path+".cosmic-animation-original",temporary=path+".cosmic-animation-new";
                byte[] original=File.ReadAllBytes(File.Exists(backup)?backup:path),updated=Merge(original,levelArchives);
                byte[] current=File.ReadAllBytes(path);
                using(var hash=SHA256.Create())if(Convert.ToBase64String(hash.ComputeHash(current))==Convert.ToBase64String(hash.ComputeHash(updated)))continue;
                if(File.Exists(backup))using(var hash=SHA256.Create()) {
                    string currentHash=Convert.ToBase64String(hash.ComputeHash(current));
                    // A byte-identical output of our previous converter is a
                    // supported upgrade, not an arbitrary third-party edit.
                    if(currentHash!=Convert.ToBase64String(hash.ComputeHash(original)) &&
                       currentHash!=Convert.ToBase64String(hash.ComputeHash(Merge(original,baselineLevelArchives))) &&
                       currentHash!=Convert.ToBase64String(hash.ComputeHash(Merge(original,fourArmsLevelArchives))) &&
                       currentHash!=Convert.ToBase64String(hash.ComputeHash(Merge(original,ordinaryArchives,false))) &&
                       currentHash!=Convert.ToBase64String(hash.ComputeHash(Merge(original,previousLevelArchives))) &&
                       currentHash!=Convert.ToBase64String(hash.ComputeHash(Merge(original,previousUltimateLevelArchives))) &&
                       !SameExceptClips(current,updated,importedClips))
                        throw new IOException("Another patch modified the animation bank: "+Path.GetFileName(path));
                }
                if(!File.Exists(backup))File.WriteAllBytes(backup,original);
                File.WriteAllBytes(temporary,updated);File.Replace(temporary,path,null);
            }
            }
        }
    }
}
