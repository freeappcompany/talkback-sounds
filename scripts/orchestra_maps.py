"""VSCO 2 CE individual players, instrument sections, string registers and tape banks."""
from functools import lru_cache
import re
from statistics import median
import numpy as np
import soundfile as sf
from mapping import note, multisample, adjust, levels, db
from pack_audio import preset, CC0, BY4

VSCO = "https://versilian-studios.com/vsco-community/"
AUTHORS = "VSCO 2 Community Edition, Versilian Studios and Sam Gossner, with Ivy Audio and Simon Dalzell. Remapped and levelled by Talkback Studio."
VOICES = "https://github.com/thepok/epic-choir"
VOCAL_CREDIT = ("VocalSet by J. Wilkins, P. Seetharaman, A. Wahl and B. Pardo, 2018, "
                "https://doi.org/10.5281/zenodo.1442513. Vowel sections edited and layered by thepok for epic-choir. "
                "Remapped and levelled by Talkback Studio. Please credit VocalSet and epic-choir in published work using these voices.")
PLAYERS = {
    # folder, long, short, swell, panel, display
    "contrabass": ("Strings/Solo Contrabass","SusNV","Spic","Trem",0,"Contrabass"),
    "cellos": ("Strings/Cello Section","susvib","spic","trem",0,"Cellos"),
    "violas": ("Strings/Viola Section","susvib","spic","trem",0,"Violas"),
    "violins": ("Strings/Violin Section","susVib","Spic","Trem",0,"Violins"),
    "trombone": ("Brass/Tenor Trombone","sus","stac","sus",1,"Tenor Trombone"),
    "horn": ("Brass/F Horn","sus","stac","sus",1,"French Horn"),
    "trumpet": ("Brass/Trumpet","sus","stac","sus",1,"Trumpet"),
    "bassoon": ("Woodwinds/Bassoon","sus","stac","sus",2,"Bassoon"),
    "clarinet": ("Woodwinds/Clarinet","susLong","stac","susLong",2,"Clarinet"),
    "oboe": ("Woodwinds/Oboe","Sus","Stacc","Sus",2,"Oboe"),
    "flute": ("Woodwinds/Flute","susNV","stac","susvib",2,"Flute"),
}
DESKS = [
    [("contrabass",24,40),("cellos",41,53),("violas",54,64),("violins",65,96)],
    [("trombone",24,48),("horn",49,62),("trumpet",63,96)],
    [("bassoon",24,48),("clarinet",49,60),("oboe",61,71),("flute",72,96)],
]
DYNAMICS = {2:[74],3:[47,92],4:[34,68,101]}


@lru_cache(maxsize=64)
def takes(raw,player,style):
    folder = raw/"VSCO-2-CE"/PLAYERS[player][0]/PLAYERS[player][style+1]
    result = []
    for p in sorted(folder.glob("*.wav")):
        m = re.search(r"(?:^|_)([A-G]#?-?\d)_v(\d+)(?:_(?:rr)?(\d+))?",p.stem,re.I)
        if not m: raise ValueError(p)
        result.append((note(m[1],72),int(m[2]),int(m[3] or 1),p))
    if not result: raise ValueError(folder)
    return result


def player_zones(raw,player,style,low,high,target,**options):
    source = takes(raw,player,style)
    zones = multisample(source,low,high,limits=DYNAMICS,tracking=.50 if style!=1 else .62,**options)
    adjust(zones,target,safety=-3.0)
    # Compensate for changes in recording level along a player's register.
    # Preserve the dynamics and alternates by trimming the entire key together.
    roots = {}
    for z in zones:
        if z["loud"]==127:
            roots.setdefault(z["root"],[]).append(db(levels(z["_path"])[1])+z["gain"])
    for z in zones:
        lift = max(-6,min(20,(target-median(roots[z["root"]]))*.80))
        cap = -1.5-db(levels(z["_path"])[0])
        z["gain"] = round(min(cap,z["gain"]+lift),3)
    return zones


def chamber_patches(label,model,solo=False):
    base = dict(model=model,shape=0 if solo else 1,main=.80,expression=.78,output=.79)
    return [preset(label+" Long",**base,articulation=0,attack=.13,release=.34,reverb=.24,width=.74),
            preset(label+" Short",**base,articulation=1,attack=.01,release=.12,reverb=.14,width=.68),
            preset(label+" Swell",**base,articulation=2,attack=.15,release=.59,reverb=.43,width=.89)]


def chamber(a):
    if a.wants("chamber-players"):
        zones = []
        patches = []
        for model,desks in enumerate(DESKS):
            for player,low,high in desks:
                for style in range(3):
                    section = player_zones(a.raw,player,style,low,high,-20,
                                           articulation=style,model=model,layer=1)
                    zones += section
                    zones += [z|dict(model=3,gain=round(z["gain"]-6.2,3),pan=(-.17,.16,0)[model]) for z in section]
            patches += chamber_patches(["String Desks","Brass Desks","Wind Desks"][model],model)
        patches += chamber_patches("All Players",3)
        a.save("chamber-players","chamber","Eleven Desks","Strings, brass and winds split by register. Full layers all three sections.",0,
               AUTHORS,CC0,VSCO,patches,zones)
    for player,(folder,sus,short,swell,model,label) in PLAYERS.items():
        slug = "chamber-"+player
        if not a.wants(slug): continue
        zones = []
        for style in range(3):
            zones += player_zones(a.raw,player,style,24,96,-20,layer=1,articulation=style)
        description = ["Sustained bowing, short strokes and tremolo swells.",
                       "Sustained and staccato attacks, with a slow swell setting.",
                       "Long and short attacks, with a slow swell setting."][model]
        a.save(slug,"chamber",label,description+" Use the Main mic for the recording.",model,
               AUTHORS,CC0,VSCO,chamber_patches(label,model,model!=0 or player=="contrabass"),zones)


def registers(a):
    # The upper and lower stops sound an octave above and below the key.
    for slug,title,style,tag in [("bowed-registers","Bowed Registers",0,"Rosin"),
                               ("tremolo-registers","Tremolo Registers",2,"Tremolo"),
                               ("short-registers","Short Registers",1,"Spiccato")]:
        if not a.wants(slug): continue
        zones = []
        for layer,(player,shift) in enumerate([("violins",12),("violas",0),("cellos",-12),("contrabass",-24),
                                                ("horn",0),("trumpet",0)]):
            group = player_zones(a.raw,player,style,36+shift,84+shift,-21.5,layer=layer)
            for z in group:
                for key in ["root","low","high"]: z[key] -= shift
            zones += group
        voices = []
        for name,levels,attack,chorus,mode in [
            (" Choir",[.84,.85,.77,.34,0,0],.21,.32,0),
            (" Brass",[.53,.39,.78,.28,.84,.71],.13,.53,1),
            (" Velvet",[.53,.89,.82,.59,.19,.09],.41,.63,2),
            (" High",[1,.72,.47,.12,0,.3],.09,.49,1)]:
            parts = dict(zip(["violin","viola","cello","bass","horn","trumpet"],levels))
            voices.append(preset(tag+name,**parts,attack=min(.035,attack) if style==1 else attack,
                                 release=.26 if style==1 else .51,chorus=chorus,ensemble=mode,reverb=.24,output=.74))
        a.save(slug,"strings",title,"Six live faders for violin, viola, cello, bass, horn and trumpet recordings.",0,
               AUTHORS,CC0,VSCO,voices,zones)


def tape_patches(tag,model):
    return [preset(tag+" Original",model=model,speed=1,reverse=0,age=.09,wow=.08,flutter=.11,
                   attack=.06,release=.22,delay=0,reverb=.19,output=.75),
            preset(tag+" Old Print",model=model,speed=1,reverse=0,tone=.36,age=.66,wow=.42,flutter=.31,
                   attack=.18,release=.41,delay=.14,reverb=.29,output=.81),
            preset(tag+" Half Speed",model=model,speed=0,reverse=0,age=.37,wow=.27,flutter=.16,
                   attack=.09,release=.48,delay=.23,reverb=.4,output=.73)]


def vowel_start(path):
    """Leave a natural breath before the vowel, aligned between dynamics and sections."""
    with sf.SoundFile(path) as sample:
        # The source takes have up to 600 ms of lead-in. Only move the
        # start marker. Leave the waveforms and their natural fades intact.
        step = sample.samplerate // 100
        x = sample.read(dtype="float32", always_2d=True)
        windows = x[:len(x)//step*step].reshape((-1,step,sample.channels))
        envelope = np.sqrt((windows**2).mean(axis=(1,2)))
        onset = int(np.argmax(envelope > .13*envelope.max()))
        return max(8,min(80,onset-4))*step


def choir(raw,vowel):
    # These are the publisher's isolated vowel multisamples. The three
    # dynamic recordings are selected by key velocity in Talkback.
    zones = []
    for part,lo,hi in [("B",36,49),("T",50,58),("A",59,66),("S",67,84)]:
        items = []
        for path in sorted((raw/("vowel"+part.lower())/"samples"/part).glob(part+"_"+vowel+"_*.wav")):
            _,_,dyn,pitch = path.stem.split("_")
            items.append((note(pitch),["p","mf","f"].index(dyn),1,path))
        section = multisample(items,lo,hi,limits={3:[50,91]},tracking=.47)
        for z in section:
            z["start"] = vowel_start(z["_path"])
        zones += adjust(section,-21.0)
    return zones


def tapes(a):
    for slug,model,tag,style in [("flute-reels",0,"Silver Flute",0),("vibrato-reels",0,"Flute Vibrato",2),
                                 ("violin-reels",2,"String Tape",0),("tremolo-reels",2,"Tremolo Tape",2)]:
        if not a.wants(slug): continue
        if model==0:
            zones = player_zones(a.raw,"flute",style,36,84,-20)
        else:
            zones = []
            for player,lo,hi in DESKS[0]:
                zones += player_zones(a.raw,player,style,max(lo,36),min(hi,84),-20)
        a.save(slug,"tape",tag,"Orchestral recordings through the tape transport with three playback settings.",
               model,AUTHORS,CC0,VSCO,tape_patches(tag,model),zones)
    for vowel in ["ah","oh","oo","eh","ee"]:
        slug = "tape-voices-"+vowel
        if not a.wants(slug): continue
        title = "Choir "+vowel.title()
        a.save(slug,"tape",title,"Four vocal sections, three dynamics. Copy the VocalSet credit from Sources & licences when publishing.",1,
               VOCAL_CREDIT,BY4,VOICES,tape_patches(title,1),choir(a.raw,vowel))
