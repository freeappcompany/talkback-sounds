"""VCSL keyed voices, registered stops and pitched source recordings."""
from collections import defaultdict
import re
import soundfile as sf

from mapping import zone, only, note, multisample, adjust
from pack_audio import preset, CC0
from keyboard_maps import keys

VCSL = "https://github.com/sgossner/VCSL"
CREDIT = "Versilian Studios, Versilian Community Sample Library. Remapped and levelled by Talkback Studio."


def tx(a):
    for slug,kind,voice,c4,low,high in [
        ("tx-clavisynth","clav","Clavisynth",84,24,100),
        ("tx-ivory","electric","FM Piano",60,21,108)]:
        if not a.wants(slug): continue
        root = a.raw/"VCSL"/"Electrophones"/"TX81Z"/voice
        items = []
        for p in sorted(root.glob("*.wav")):
            key,dyn = p.stem.split("_")[-2:]
            items.append((note(key,c4),int(dyn.removeprefix("vl")),1,p))
        zones = multisample(items,low,high,limits={3:[54,96]},tracking=.72)
        if kind=="clav":
            title = "TX Clavisynth"
            desc = "A sampled Yamaha TX81Z clav patch with three dynamics through the Clav amplifier."
            presets = [
                preset("TX Clav Direct",model=2,auto=0,wah=0,damper=.24,drive=.17,tone=.53,reverb=.11,output=.73),
                preset("TX Pedal Snap",model=1,auto=1,wah=.55,damper=.35,drive=.29,tone=.69,reverb=.09,output=.64),
                preset("TX Tremolo Clav",model=0,auto=0,wah=.18,tremolo=.52,damper=.16,drive=.08,reverb=.32,output=.75)]
        else:
            title = "TX Electric"
            desc = "A Yamaha TX81Z electric piano patch, sampled at three strengths."
            presets = keys(0,["TX Glass Tines","TX Stereo Lift","TX Electric Phase"])
        a.save(slug,kind,title,desc,0,CREDIT,CC0,VCSL,presets,adjust(zones,-20))


def stops(folder, c4, transpose, layer):
    notes = {}
    for p in sorted(folder.glob("*.wav")):
        tag = re.search(r"_([A-G]#?-?\d)(?:_|$)",p.stem)[1]
        notes[note(tag,c4)] = p
    if not notes:
        raise ValueError(folder)
    by_sound = defaultdict(list)
    # Fold the top and bottom like a tonewheel manual instead of stretching
    # a single pipe several octaves. Each drawbar remains independent.
    for key in range(12,109):
        playing = key+transpose
        while playing<min(notes)-2: playing+=12
        while playing>max(notes)+2: playing-=12
        take = min(notes,key=lambda x:(abs(playing-x),x))
        root = key + take-playing
        by_sound[notes[take],root].append(key)
    zones = []
    for (p,root),row in by_sound.items():
        f = sf.info(p)
        first = int(f.frames*.25)
        end = int(f.frames*.72)
        for manual in (0,1):
            zones.append(zone(p,root,min(row),max(row),tracking=0,model=manual,layer=layer,
                              loopStart=first,loopEnd=end,crossfade=min(first//2,round(f.samplerate*.18))))
    return zones


def registration(name,upper,lower,speed,drive,reverb,output):
    values = {m+str(i):int(v) for m,s in [("upper",upper),("lower",lower)] for i,v in enumerate(s)}
    return preset(name,**values,speed=speed,drive=drive,reverb=reverb,output=output,percussion=0,click=.06,leakage=.04)


def organs(a):
    folder = a.raw/"VCSL"/"Aerophones"/"Edge-blown Aerophones"
    r = folder/"Renaissance Organ"
    pipe = folder/"Pipe Organ"
    for slug,title,desc,upper,bottom,tag in [
        ("renaissance-stops","Renaissance Stops","Recorded eight and four foot stops on two manuals, with rotary speaker.",
         (r/"4'",84),(r/"8'",72),"Chapel"),
        ("quiet-pipes","Quiet Pipes","A quiet pipe organ manual and pedal rank arranged across all nine drawbars.",
         (pipe/"Quiet",72),(pipe/"Quiet Pedal",72),"Pipes"),
        ("chapel-plenum","Full Registration","The full Renaissance registration paired with the softer eight foot stop.",
         (r/"Full",72),(r/"8'",72),"Plenum")]:
        if not a.wants(slug): continue
        zones = []
        for i,interval in enumerate([-12,7,0,12,19,24,28,31,36]):
            stop = bottom if i in (0,2) else upper
            group = stops(*stop,interval,i)
            level = -26 if i==2 else -28 if i in (0,3) else -33
            zones.extend(adjust(group,level+(4 if slug=="quiet-pipes" else 0)))
        a.save(slug,"tonewheel",title,desc,0,CREDIT,CC0,VCSL,[
            registration(tag+" Eight Foot","008300000","608000000",0,.05,.22,.74),
            registration(tag+" Turning","738604020","607310000",1,.22,.20,.63),
            registration(tag+" High Windows","428656453","607500200",2,.08,.42,.55),
            registration(tag+" Lower Loft","848100000","808300000",0,.14,.31,.68)],zones)


# Absolute pitches measured from the sustained portion of each source, in
# scientific pitch notation. Keep the unmodified pitch in the asset. A zone
# sets the pitch center and fine trim, which also work for reverse playback.
SOURCES = [
    ("crystal","Wine Glass","Glass","**/Sustains/Fast/glass1_*_main.wav",75,-34,.33,.15,.78),
    ("bowed","Bowed Vibes","Vibes","**/Vibes_bowed_E3_*.wav",64,1,.21,.115,.39),
    ("tines","Kalimba","Mbira","**/MBira3_*_C#3_k16_*.wav",61,45,.065,.016,.23),
    ("bells","Glockenspiel","Glock","**/glock_loud_C5_*.wav",84,-9,.041,0,.138),
    ("flue","Eight Foot Pipe","Flue","**/RenOrgan_8foot_Room_C3_*.wav",60,1,.29,.12,.66),
    ("dx","FM Electric","FM","**/FMPiano_C4_vl2.wav",60,1,.083,.01,.32),
]


def recorders(a):
    for ident,title,tag,pattern,key,cents,center,start,end in SOURCES:
        for kind in ("glass","reel"):
            slug = kind+"-"+ident
            if not a.wants(slug): continue
            p = only(a.raw/"VCSL",pattern)
            # The grain engine plays the body of the sound, while the
            # transport starts at the head. Meter those two paths separately.
            trim = {"glass":{"bells":8,"dx":4,"crystal":2},
                    "reel":{"bowed":10,"crystal":7,"flue":4,"dx":4,"tines":3}}
            target = (-20 if kind=="glass" else -22)+trim[kind].get(ident,0)
            zones = adjust([zone(p,key,0,127,cents=cents,tracking=.84)],target)
            if kind=="glass":
                presets = [
                    preset(tag+" Mist",position=center,spread=.16,size=.45,density=.57,drift=.10,
                           pitch=.50,motion=.035,width=.69,reverb=.29,output=.71),
                    preset(tag+" Under Ice",position=center+.03,spread=.24,size=.68,density=.65,
                           pitch=0,motion=.074,drift=.16,delay=.19,reverb=.48,output=.68),
                    preset(tag+" Sparks",position=center,spread=.12,size=.13,density=.74,drift=.12,
                           pitch=1,motion=.066,width=.97,delay=.28,reverb=.28,output=.75)]
                desc = "A pitched source for Glass. Explore the attack, sustain and overtones with Position."
            else:
                presets = [
                    preset(tag+(" Bow Contact" if ident=="bowed" else " Full Reel"),model=0,speed=1,
                           start=.086 if ident=="bowed" else 0,end=1,loop=0,reverse=0,wow=.07,age=.08,drive=.14,output=.74),
                    preset(tag+" Slow Spool",model=1,speed=0,start=start,end=end,loop=1,reverse=0,wow=.25,age=.45,drive=.3,output=.71),
                    preset(tag+" Backspin",model=2,speed=1,start=start,end=end,loop=1,reverse=1,wow=.34,age=.63,drive=.31,output=.76)]
                desc = "A pitched source for Reel, with the full take, a half-speed loop and a reverse setting."
            a.save(slug,kind,title+(" Grains" if kind=="glass" else " Tape"),desc,0,
                   CREDIT,CC0,VCSL,presets,zones)
