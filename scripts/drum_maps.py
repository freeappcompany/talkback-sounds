"""Map individual drum strokes to the ten Studio Drums pieces shared with Drum Trigger."""
from collections import defaultdict
from functools import lru_cache
import re
import numpy as np
from build import DRUMS, check
from pack_audio import preset,CC0
from mapping import zone,levels,db

KARORYFER = "https://shop.karoryfer.com/pages/free-samples"
VIRTUOSITY = "https://versilian-studios.com/virtuosity-drums/"
JAZZ = ("Virtuosity Drums 0.925, Versilian Studios, drums played by Austin McMahon. "
        "Microphones selected, grouped and levelled by Talkback Studio.")
STROKES = {item["key"]:len(item["articulations"]) for item in DRUMS}
HEADROOM = {36:-5.5,38:-6,50:-7,47:-7,45:-7,42:-12,49:-10,57:-10,51:-11,55:-12}


def kit_presets(tag,model=0):
    return [preset(tag+" Natural",model=model,tune=0,decay=1.22,overhead=.59,room=.29,drive=.045),
            preset(tag+" Damped",model=model,tune=1,decay=.52,overhead=.28,room=.10,drive=.15),
            preset(tag+" Wide",model=model,tune=-1.5,decay=1.36,overhead=.81,room=.64,drive=.08)]


def karoryfer(names):
    return ("Karoryfer Samples, "+names+". Individual hits selected, mapped and levelled by Talkback Studio.")


@lru_cache(maxsize=2048)
def microphones(folder,pattern,limit):
    files = sorted(folder.glob(pattern))
    out = defaultdict(dict)
    for p in files:
        m = re.search(r"_vl(\d+)(?:_rr(\d+))?(?:_\w+)?$",p.stem,re.I)
        if not m: continue
        v,rr = int(m[1]),int(m[2] or 1)
        if rr>limit: continue
        check(rr not in out[v],f"Ambiguous stroke {p}")
        out[v][rr] = p
    if not out:
        raise ValueError(f"No takes for {folder}/{pattern}")
    return dict(out)


def microphone_hits(key,stroke,mics,*,model=None,cents=0,gain=0,tracking=.50):
    """Treat all microphones of one strike as a unit, including the RR counter."""
    check(0<=stroke<STROKES[key] and mics, f"Bad stroke {key}/{stroke}")
    layers = []
    first = mics[0][1]
    dynamics = sorted(first)
    for lane,group,attenuation in mics:
        check(set(group)==set(first) and all(set(group[v])==set(first[v]) for v in group),
              f"Unpaired microphones on {key} {stroke}: {next(iter(next(iter(group.values())).values()))}")
        peaks = [db(levels(p)[0]) for row in group.values() for p in row.values()]
        # A common peak reference for the mic, preserving the recorded
        # strength of softer dynamics and differences between alternates.
        offset = min(HEADROOM[key]+gain+attenuation-float(np.percentile(peaks,98.5)),-1-max(peaks))
        for i,v in enumerate(dynamics):
            soft,loud = i*127//len(dynamics)+1,(i+1)*127//len(dynamics)
            for alt,rr in enumerate(sorted(first[v])):
                p = group[v][rr]
                layers.append(zone(p,key,key,key,soft,loud,model=model,articulation=stroke,layer=lane,
                                   alternate=alt,alternates=len(first[v]),tracking=tracking,cents=cents or None,
                                   gain=round(offset,3)))
    return layers


def record_rusty(a,key,stroke,name,*,cents=0,gain=0,mini=False):
    piece,take = name.split("/")
    folder = a.raw/"rusty"/"Samples"/piece/take
    close = "top" if (folder/"top").is_dir() else "kick" if (folder/"kick").is_dir() else "cl"
    if mini:
        mics = [(None,microphones(folder/close,"*.flac",1),0)]
    else:
        mics = [(0,microphones(folder/close,"*.flac",64),0),
                (1,microphones(folder/"oh","*.flac",64),-3)]
        if (folder/"btm").is_dir():
            mics.append((0,microphones(folder/"btm","*.flac",64),-9))
    return microphone_hits(key,stroke,mics,cents=cents,gain=gain)


# Second gestures on a single-articulation cymbal or drum use a gentler
# or transposed strike. See the table in CREDITS.md for substitutions.
def rusty_cymbals(a,texture="sticks",mini=False):
    mallet,brush = texture=="mallet",texture=="brush"
    tool = texture if mallet or brush else "cr"
    ride = "ride_sizzle_19" if brush else "ride_22"
    settings = {
        49:[("crash_17/"+tool,0,0),("crash_17/brush",0,-2)],
        57:[("crash_sizzle_17/"+tool,0,0),("crash_sizzle_17/rd",0,-2)],
        51:[(ride+"/"+(texture if mallet or brush else "rd"),0,0),(ride+"/bl",0,0),(ride+"/ed",0,0)],
        55:[("stack_3_layer/ed",0,0),("stack_3_layer/mid",0,-1)]}
    if mini:
        settings = {49:[("crash_17/cr",0,0),("crash_17/cr",75,-3)],
                    57:[("crash_sizzle_17/cr",0,0),("crash_sizzle_17/cr",-61,-3)],
                    51:[("ride_22/rd",0,0),("ride_22/bl",0,0),("ride_22/ed",0,0)],
                    55:[("stack_3_layer/ed",0,0),("stack_3_layer/mid",0,-1)]}
    return [z for key,rows in settings.items() for i,(name,c,g) in enumerate(rows)
            for z in record_rusty(a,key,i,name,cents=c,gain=g,mini=mini)]


def rusty(a):
    for slug,title,tag,tool in [("big-rusty","Big Rusty Drums","Rusty","sticks"),
                                ("rusty-felt","Big Rusty Mallets","Felt","mallet"),
                                ("rusty-wire","Big Rusty Brushes","Wire","brush")]:
        if not a.wants(slug): continue
        brush = tool=="brush"
        centre = tool if tool!="sticks" else "center"
        hat = "_brush" if brush else ""
        settings = {
            36:["kick_24/kick","kick_24_nodamp/kick"],
            38:["snare_14/"+centre,"snare_14/rimshot","snare_14/sidestick"],
            50:["tom_14/"+centre,"tom_14/rc"],
            47:["tom_15/"+centre,"tom_15/rc"],
            45:["tom_18/"+centre,"tom_18/rc"],
            42:["hihat_14/cl"+hat,"hihat_14/open"+hat,"hihat_14/chik"]}
        zones = [z for k,options in settings.items() for i,name in enumerate(options)
                 for z in record_rusty(a,k,i,name)]
        zones += rusty_cymbals(a,tool)
        a.save(slug,"drums",title,"Large shells, a 24-inch bass drum and two bright crashes. Close and overhead microphones.",
               2,karoryfer("Big Rusty Drums"),CC0,KARORYFER,kit_presets(tag,2),zones)


def dry_shells(a,*,mini=False):
    sample_root = a.raw/"dry"/"Gogodze_Phu_vol_II"/"Samples"
    options = {36:[("ks",0,0),("ks",-75,-3)],42:[("hc",0,0),("ho",0,0),("hf",0,0)],
               50:[("th",0,0),("th",96,-2)],47:[("tm",0,0),("tm",96,-2)],45:[("tl",0,0),("tl",96,-2)]}
    if not mini: options[38] = [("sc",0,0),("se",0,0),("ss",0,0)]
    zones = []
    for key,parts in options.items():
        close = {36:"kick",38:"snare"}.get(key,"front")
        for i,(tag,c,g) in enumerate(parts):
            paths = [(None,close,0)] if mini else [(0,close,0),(1,"oh",-3),(2,"wndw",-5)]
            mics = [(k,microphones(sample_root/(name+"_mic"),tag+"_vl*.wav",2 if mini else 64),amount)
                    for k,name,amount in paths]
            zones += microphone_hits(key,i,mics,cents=c,gain=g)
    return zones


def dry(a):
    if not a.wants("dry-studio"): return
    zones = dry_shells(a)+rusty_cymbals(a,mini=True)
    a.save("dry-studio","drums","Seventies Studio","Gogodze Phu shells and hats with Big Rusty cymbals. Front, overhead and window microphones.",
           1,karoryfer("Gogodze Phu Vol II and Big Rusty Drums"),CC0,KARORYFER,kit_presets("Dry Room",1),zones)


def snare_sets(a):
    # Three snare choices in each pack. The rest of the kit is fully mapped
    # so opening one in Studio Drums is just as useful as in Drum Trigger.
    choices = [
        ("snare-foundry","Foundry Snares",[("14a","Aluminium 14"),("14p","Maple 14"),("13b","Birch 13")]),
        ("snare-compact","Compact Snares",[("10","Ash 10"),("12","Steel 12"),("14d","Maple 5")]),
        ("snare-low","Deep Snares",[("16","Sapele 16"),("20","Poplar 20"),("22","Mahogany 22")]),
        ("snare-odd","Heavy Snares",[("14s","Birch 14"),("20m","Alder 20"),("14t","Mystery 14")])]
    for slug,title,drums in choices:
        if not a.wants(slug): continue
        zones = dry_shells(a,mini=True)+rusty_cymbals(a,mini=True)
        presets = []
        for model,(name,label) in enumerate(drums):
            basic = name+"_basic"
            special = {"14a":("14a_rimshot","sr"),"13b":("13b_rimshot","sn"),
                       "14p":("14p_muted","sm"),"14d":("14d_brush","sb"),
                       "10":("10_brush","sb"),"20m":("20m_tight","sn"),
                       "20":("20_prep","sn"),"22":("22_spring","sn")}.get(name,(basic,"sn"))
            for stroke,(folder,take) in enumerate([(basic,"sn"),special,(basic,"ss")]):
                root = a.raw/"snares"/"Samples"/folder
                mics = [(lane,microphones(root/mic,take+"_vl*_rr*.flac",64),g)
                        for lane,mic,g in [(0,"top",0),(0,"btm",-10),(1,"oh",-3)]]
                zones += microphone_hits(38,stroke,mics,model=model,cents=120 if stroke==1 and folder==basic else 0)
            presets += [preset(label,model=model,decay=1.15,overhead=.57,room=.19,drive=.08,tune=0),
                        preset(label+" Tight",model=model,decay=.53,overhead=.38,room=.14,drive=.13,tune=1.5)]
        desc = ", ".join(label for _,label in drums)+". Three snare choices in a complete kit, also available in Drum Trigger."
        a.save(slug,"drums",title,desc,0,karoryfer("Frankensnare, Gogodze Phu Vol II and Big Rusty Drums"),CC0,KARORYFER,presets,zones)


def swirly(a):
    for slug,title,tag,street in [("swirly-brushes","Swirly Brushes","Swirly",False),
                                  ("swirly-cajon","Cajon and Brushes","Cajon",True)]:
        if not a.wants(slug): continue
        root = a.raw/"brush"/"Samples"
        settings = {
            36:["cajon_kick" if street else "marching_kick","kick_buzz"],
            38:["snare_main","snare_edge","snare_dig"],
            50:["hbongo","darbouka"] if street else ["tom_vhi","tom_mhi"],
            47:["lbongo","cowbell"] if street else ["tom_xmed","tom_mlow"],
            45:["djembe","tom_floor"] if street else ["tom_floor","tom_mlow"],
            42:["hat_tight" if street else "hat_closed","hat_open","hat_foot"],
            49:["crash","crash_broken"],57:["china","crash_broken"],
            51:["ride","cowbell","china"],55:["splash","splash_broken"]}
        zones = []
        for key,list_ in settings.items():
            for stroke,name in enumerate(list_):
                suffix = {"marching_kick":"reso","cajon_kick":"rear"}.get(name,"top" if name.startswith("snare") else None)
                pattern = "*_"+suffix+".wav" if suffix else "*.wav"
                mics = [(0,microphones(root/name,pattern,64),0),
                        (1,microphones(root/"wet"/name,pattern,64),-4),
                        (2,microphones(root/"wetter"/name,pattern,64),-7)]
                zones += microphone_hits(key,stroke,mics,tracking=.43)
        desc = ("Cajon kick, bongos and djembe on the toms, with brushed snare and cymbals." if street else
                "Wire brushes and a marching kick. Blend the direct sound and two ambience returns.")
        a.save(slug,"drums",title,desc,1,karoryfer("Swirly Drums"),CC0,KARORYFER,kit_presets(tag,1),zones)


def virtuosity(a):
    for slug,title,tag,lofi in [("virtuosity-jazz","Virtuosity Jazz","Jazz Room",False),
                               ("virtuosity-vintage","Virtuosity Vintage","Club",True)]:
        if not a.wants(slug): continue
        root = a.raw/"virtuosity"/"Samples"
        snare = "snareoff" if lofi else "snare"
        settings = {
            36:[("kick","snon",0),("kick","snoff",-50)],
            38:[(snare,"center",0),("snare","rimshot",0),(snare,"crossstick",0)],
            50:[("htom","center",0),("htom","offcenter",0)],
            47:[("ltom","muted",340),("ltom","offcenter",340)],
            45:[("ltom","center",0),("ltom","rimshot",0)],
            42:[("hh","closed",0),("hh","open",0),("hh","pedal",0)],
            49:[("crash","crash",0),("crash","crash",-90)],
            57:[("crash","sizzle",0),("crash","sizzle",90)],
            51:[("flatride" if lofi else "ride","ride",0),("ride","bell",0),("flatride","crash",0)],
            55:[("flatride","crash",460),("flatride","ride",460)]}
        zones = []
        for key,parts in settings.items():
            front = "lofi" if lofi else {36:"kickmic",38:"snaremic"}.get(key,"mid")
            for stroke,(drum,take,cents) in enumerate(parts):
                mics = [(lane,microphones(root/mic/drum,f"{mic}_{drum}_{take}_vl*.flac",64),trim)
                        for lane,mic,trim in [(0,front,0),(1,"oh",-3),(2,"room",-4)]]
                zones += microphone_hits(key,stroke,mics,cents=cents,tracking=.37)
        desc = ("Vintage mono microphone, wire-off snare, flat ride and stereo overheads and room." if lofi else
                "Close and mid microphones, stereo overheads and room. Thirty-six snare dynamics.")
        a.save(slug,"drums",title,desc,0,JAZZ,CC0,VIRTUOSITY,kit_presets(tag),zones)


def percussion(a):
    if not a.wants("virtuosity-percussion"): return
    root = a.raw/"virtuosity"/"Samples"/"perc"
    play = {
        36:[("tumba","Tumba_24_HitN"),("conga","Conga_22_HitN")],
        38:[("claves","Claves1_Hit"),("guiro","Guiro_Fast"),("guiro","Guiro_Med")],
        50:[("bongoh","BongoH_Hit1"),("agogo","Agogo_High")],
        47:[("bongol","BongoL_Hit1"),("agogo","Agogo_Low")],
        45:[("conga","Conga_22_HitN"),("conga","Conga_17_HitHM1")],
        42:[("shaker","LShaker_Shake1D"),("shaker","LShaker_Shake1U"),("cabasa","Cabasa1_Rub")],
        49:[("tambourine","Tamb1_Shake"),("sleighbells","Sleighbells_Hit")],
        57:[("sleighbells","Sleighbells_Hit"),("tambourine","Tamb1_Shake")],
        51:[("cowbell","Cowbell1_Normal"),("agogo","Agogo_High"),("agogo","Agogo_Low")],
        55:[("triangle","Triangle1_Hit"),("triangle","Triangle1_HitM")]}
    zones = []
    for key,parts in play.items():
        for stroke,(drum,tag) in enumerate(parts):
            mics = []
            for lane,mic,trim in [(0,"close",0),(1,"oh",-3),(2,"room",-4)]:
                takes = defaultdict(dict)
                for p in sorted((root/mic/drum).glob(tag+"_*.wav")):
                    m = re.search(r"(?:_v(\d+)|_(\d+)_\d+)?_rr(\d+)_",p.name)
                    if not m: raise ValueError(p)
                    dyn,rr = int(m[1] or m[2] or 1),int(m[3])
                    check(rr not in takes[dyn],str(p))
                    takes[dyn][rr] = p
                check(takes,f"No takes at {mic}/{drum}/{tag}")
                mics.append((lane,takes,trim))
            zones += microphone_hits(key,stroke,mics,tracking=.74)
    a.save("virtuosity-percussion","drums","Virtuosity Percussion",
           "Tumba on kick, claves on snare, bongos and conga on toms, shaker on hats and bells on cymbals.",
           0,JAZZ,CC0,VIRTUOSITY,kit_presets("Hand Room"),zones)
