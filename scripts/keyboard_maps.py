"""Piano, tine, reed and plucked keyboard sessions, plus two acoustic guitars."""
from mapping import only, sfz_notes, adjust, extend
from pack_audio import preset, CC0, BY3, BY4

VCSL_KEYS = "https://versilian-studios.com/vcsl-keys/"
FREEPATS = "https://freepats.zenvoid.org/"
RHODES = "https://github.com/sfzinstruments/jlearman.jRhodes3d"
GREG = "https://github.com/sfzinstruments/GregSullivan.E-Pianos"
MARTIN = "https://github.com/sfzinstruments/Discord-SFZ-GM-Bank/blob/7a9c478fe331f94f246d33332f0adedb25bbbe27/Discord%20GM/Melodic/026-Acoustic%20Guitar%20%28steel%29.sfz"


def piano_presets(model, names, *, player=False, tone=0.52, age=0.02, output=0.79):
    base = dict(model=model,player=.80 if player else .46,close=.58 if player else .80,
                room=.28,tone=tone,age=age,touch=.5,felt=.03,reverb=.11,width=.76,
                keyRelease=.30,damper=.59,pedal=.24,tape=0,output=output)
    return [preset(names[0],**base),
            preset(names[1],**(base|dict(felt=.49,tone=tone-.10,reverb=.23,decay=.39,
                                          touch=.32,age=age+.08,width=.61,tape=.14,output=output+.045))),
            preset(names[2],**(base|dict(tone=tone+.10,touch=.42,width=.94,reverb=.39,roomSize=.77,
                                          preDelay=.26,decay=.56,lowCut=.4,highCut=.79,output=output-.05)))]


# Use separate maps to keep memory bounded. Models are the instrument panels, so changing
# a panel never mutes a recorded preset with a single actual instrument.
PIANOS = [
    ("grand-k",0,"Studio K","Grand Piano, K","Player perspective with graded attacks and key releases.",
     ["K at the Bench","K Soft Cloth","K Concert Light"],.54,.02,True),
    ("grand-k-legacy",0,"Studio K Legacy","Grand Piano, K - Legacy","An earlier grand session with its own dynamics and releases.",
     ["Legacy K Natural","Legacy K Close Felt","Legacy K Recital"],.50,.09,False),
    ("grand-b-1895",1,"Model B 1895","Grand Piano, S Model B 1895","Joachim’s grand, close mics, dampers in place and the keys letting go.",
     ["1895 Close","1895 Smoke","1895 Gallery"],.51,.06,False),
    ("grand-b-open",1,"Model B Open","Grand Piano, S Model B 1895","The same 1895 instrument recorded with the sustain pedal down.",
     ["B Open Strings","B Open Hush","B Open Air"],.49,.08,False),
    ("upright-y",2,"Upright Y","Upright Piano, Y","A small upright with alternate strikes and natural key releases.",
     ["Sunlit Y","Y Behind the Curtain","Y Paint and Glass"],.56,.04,False),
    ("upright-knight",3,"Knight Upright","Upright Piano, Knight","A well-used upright with separate pedal presses, lifts and key releases.",
     ["Knight in the Room","Knight Under Felt","Knight Ballroom"],.48,.11,True),
]


def pianos(a):
    for slug,model,title,session,detail,names,tone,age,player in PIANOS:
        if not a.wants(slug): continue
        def choose(row):
            return ("locc64" not in row or (int(row["locc64"])>0)==(slug=="grand-b-open"))
        zones = sfz_notes(a.raw/"keys"/(session+".sfz"),accept=choose,ceiling=108,
                          release_trim=-13,tracking=.93,layer=1 if player else 0)
        if slug=="upright-y":
            # The SFZ intentionally disables three noisy key-off takes but
            # leaves their partners on turn 2. Use that clean take every turn.
            for z in zones:
                if z.get("trigger")==1 and (z["root"],z["soft"]) in {(55,1),(79,100),(84,100)}:
                    z.pop("alternates",None)
                    z.pop("alternate",None)
        credit = "Versilian Studios, VCSL Keys, "+session
        if slug=="upright-knight": credit += ", recorded by Simon Dalzell of Ivy Audio"
        a.save(slug,"pianos",title,detail,model,credit+". Remapped and levelled by Talkback Studio.",
               CC0,VCSL_KEYS,piano_presets(model,names,player=player,tone=tone,age=age),adjust(zones,-19.8))
    if a.wants("upright-kw"):
        zones = sfz_notes(only(a.raw/"upright","*/*.sfz"),tracking=.87,layer=1)
        a.save("upright-kw","pianos","Kawai Living Room","The player’s view of a Kawai in a living room. Two dynamics with sustained loops.",2,
               "Upright Piano KW, FreePats. Recorded by Gonzalo and Roberto, 2017, edited by Roberto. Remapped by Talkback Studio.",
               CC0,FREEPATS+"Piano/acoustic-grand-piano.html#UprightKW",
               piano_presets(2,["Living Room KW","KW Sunday Morning","KW Wide Windows"],player=True,tone=.55),adjust(zones,-20))


def keys(model,names,extra=0):
    base = dict(model=model,bass=.51,treble=.52,drive=.11,voicing=0,phaser=0,tremolo=0,drivePedal=0,
                echo=0,chorus=0,spring=0,output=.74+extra)
    if model==0:
        second = dict(tremolo=1,tremoloSpeed=.41,tremoloDepth=.55,drive=.24,voicing=1,spring=1,springMix=.17)
        third = dict(phaser=1,phaserRate=.26,phaserDepth=.71,echo=1,echoMix=.17,treble=.57,drive=.2)
    elif model==1:
        second = dict(voicing=1,drive=.34,drivePedal=1,driveTone=.46,driveGain=.25,treble=.58,output=.64)
        third = dict(tremolo=1,tremoloSpeed=.56,tremoloDepth=.61,bass=.53,voicing=2,spring=1,springMix=.24)
    elif model==2:
        second = dict(chorus=1,chorusRate=.35,chorusMix=.42,treble=.58,spring=1,springMix=.21)
        third = dict(phaser=1,phaserDepth=.51,echo=1,echoTime=.44,echoMix=.24,drive=.32,voicing=1)
    else:
        second = dict(chorus=1,chorusRate=.29,chorusMix=.52,treble=.62,spring=1,springMix=.15)
        third = dict(echo=1,echoTime=.65,echoMix=.27,spring=1,springDecay=.68,springMix=.26,treble=.45)
    return [preset(names[0],**base),preset(names[1],**(base|second)),preset(names[2],**(base|third))]


def electric(a):
    for tag,title,detail,names in [
        ("mono","Stage 73 Direct","The harp output of a 1977 Rhodes Mark I. Mono, full length, up to five dynamics.",
         ["Harp Jack 77","Suitcase Room 77","Seventy Three Phase"]),
        ("st","Stage 73 Stereo","The 1977 Stage 73 in stereo with its original bell attack and full decay.",
         ["Twin 73","73 Slow Pan","73 Halo Phase"]),
        ("sv","Stage 73 Vibrato","The stereo vibrato recording set from the same 1977 Mark I.",
         ["73 Vibrato","73 Deep Water","73 Spinning Lights"])]:
        slug = "rhodes-73-"+tag
        if not a.wants(slug): continue
        file = only(a.raw/"jlearman.jRhodes3d"/("jRhodes3d-"+tag),"*no-xfade-flac.sfz")
        zones = sfz_notes(file,tracking=.74)
        a.save(slug,"electric",title,detail,0,
               "Jeffrey Learman, jRhodes3d. Full-length samples remapped and grouped by Talkback Studio. The author permits CC0 use in your music.",
               BY4,RHODES,keys(0,names),adjust(zones,-19))
    for slug,model,title,detail,program,limits,names in [
        ("reed-ep200",1,"Wurlitzer EP200","Four levels of the reed piano, from a rounded attack to a bark.",
         "Wurlitzer EP200",(33,96),["EP200 Direct","EP200 Hot Cabinet","EP200 Slow Trem"]),
        ("pianet-type-2",2,"Pianet T","A Hohner Pianet T type 2 with separate key-off noises.",
         "Pianet T",(29,89),["Pianet T Direct","Pianet Shimmer","Pianet Reflections"]),
        ("cp80-electric-grand",3,"CP80 Electric Grand","A Yamaha electric grand across 88 keys, recorded at four dynamics.",
         "CP80",(21,108),["CP80 Open Lid","CP80 Panorama","CP80 Soundstage"])]:
        if not a.wants(slug): continue
        file = a.raw/"GregSullivan.E-Pianos"/program/(program+".sfz")
        z = extend(sfz_notes(file,tracking=.84,release_trim=-4),*limits)
        a.save(slug,"electric",title,detail,model,"Greg Sullivan, "+title+
               ". SFZ conversion by kinwie. Remapped, grouped and levelled by Talkback Studio.",
               BY3,GREG,keys(model,names),adjust(z,-18.5))


def acoustic(a):
    if a.wants("martin-hd28"):
        path = only(a.raw/"Discord-SFZ-GM-Bank","**/026-Acoustic Guitar (steel).sfz")
        a.save("martin-hd28","acoustic","Martin HD28","A 2017 steel string from the Vintage Series. Fifteen picked notes.",0,
               "Jeff Learman, Martin HD28, for kinwie’s Discord SFZ GM Bank. Remapped by Talkback Studio.",CC0,MARTIN,
               [preset("HD28 Front Row",model=0,style=1,pick=.60,body=.49,room=.10,width=.5,output=.72),
                preset("HD28 Wide Strum",model=0,style=0,pick=.48,strum=.34,humanize=.15,room=.29,width=.78,output=.66),
                preset("HD28 Short Stroke",model=0,style=2,pick=.69,room=.07,width=.35,output=.76)],
               adjust(sfz_notes(path,tracking=1),-19.2))
    if a.wants("spanish-classical"):
        a.save("spanish-classical","acoustic","Spanish Classical","Nylon strings recorded with a single condenser. Forty-eight notes across the fingerboard.",1,
               "Roberto, Spanish Classical Guitar, FreePats, 2008. Remapped by Talkback Studio.",CC0,
               FREEPATS+"Guitar/acoustic-guitar.html",
               [preset("Classical Nylon",model=1,style=1,body=.59,pick=.39,width=.55,room=.16,output=.73),
                preset("Nylon Courtyard",model=1,style=0,strum=.53,pick=.29,humanize=.26,room=.37,width=.84,output=.65),
                preset("Nylon Close Mute",model=1,style=2,pick=.43,body=.49,width=.35,room=.09,output=.78)],
               adjust(sfz_notes(only(a.raw/"nylon","*/*.sfz"),tracking=1),-19))


def harpsichords(a):
    for slug,program,title,tag in [
        ("english-jacks","English - Normal","English Harpsichord","English"),
        ("lute-stop","English - Lute","Lute Stop","Lute Stop"),
        ("italian-jacks","Italian","Italian Harpsichord","Italian"),
        ("french-jacks","French","French Harpsichord","French"),
        ("flemish-dual","Flemish - Full","Flemish Double","Flemish")]:
        if not a.wants(slug): continue
        zones = extend(sfz_notes(a.raw/"keys"/("Harpsichord, "+program+".sfz"),tracking=.36,release_trim=-13),29,88)
        a.save(slug,"clav",title,"Plucked strings and key releases through Clav’s tone controls and amplifier.",2,
               "Versilian Studios, VCSL Keys, Harpsichord, "+program+". Remapped and levelled by Talkback Studio.",
               CC0,VCSL_KEYS,
               [preset(tag+" Jacks",model=2,auto=0,wah=0,drive=.05,tone=.51,damper=.09,reverb=.16,output=.68),
                preset(tag+" Electric",model=1,auto=1,wah=.42,drive=.28,tone=.61,damper=.18,reverb=.07,output=.62),
                preset(tag+" Parlour",model=0,auto=0,wah=0,drive=.09,tone=.42,damper=.31,reverb=.45,output=.73)],
               adjust(zones,-23 if slug=="flemish-dual" else -20))


def salamander(a):
    if not a.wants("salamander-c5"): return
    file = only(a.raw/"sal","*/SalamanderGrandPianoRetuned*.sfz")
    zones = sfz_notes(file,tracking=.61,release_trim=-7,layer=0,floor=21,ceiling=108)
    for z in zones:
        if z.get("trigger",0)>1:
            z.update(alternate=int(z["_path"].stem[-1])-1,alternates=2)
    presets = piano_presets(0,["C5 Matched Pair","C5 Damask","C5 Recital"],tone=.53)
    presets += [preset("C5 Soft Action",model=0,close=.8,touch=.56,tone=.4,reverb=.18,
                       felt=.32,tape=.06,age=.08,pedal=.16,keyRelease=.21,output=.79),
                preset("C5 In Focus",model=0,close=.8,touch=.38,tone=.66,reverb=.05,
                       felt=.01,width=.53,damper=.71,tape=.03,output=.72)]
    a.save("salamander-c5","pianos","Salamander C5","A Yamaha C5 with sixteen dynamics, hammer releases, string resonances and separate pedal sounds.",0,
           "Salamander Grand Piano by Alexander Holm, FreePats FLAC edition by Roberto. Retuned mapping with pedal alternates, grouped and levelled by Talkback Studio.",
           BY3,FREEPATS+"Piano/acoustic-grand-piano.html#SalamanderGrandPiano",presets,adjust(zones,-19.5))
