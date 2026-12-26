"""Black and Blue Basses. Map the sounding octave rather than the octave used in notation."""
from mapping import note, multisample, adjust
from pack_audio import preset,CC0

SOURCE = "https://shop.karoryfer.com/pages/free-black-and-blue-basses"
CREDIT = "Black and Blue Basses, Karoryfer Samples. Remapped to sounding pitch and levelled by Talkback Studio."


def samples(a, instrument, style, dynamic, **kwargs):
    folder = a.raw/"basses"/"Samples"/instrument/style
    items = []
    for p in sorted(folder.glob("*.wav")):
        labels = p.stem.split("_")
        pitch = note(labels[1],48)
        layer = dynamic.index(labels[-2])
        items.append((pitch,layer,int(labels[-1][2:]),p))
    return multisample(items,23,72,limits={2:[63],4:[31,63,95]},**kwargs)


def basses(a):
    if a.wants("five-strings"):
        finger = samples(a,"darkblack","reg",["p","mp","mf","f"],tracking=.54,articulation=0)
        releases = samples(a,"darkblack","rel",["rel"],tracking=0,articulation=0,trigger=1,untuned=True)
        picked = samples(a,"babyblue","reg",["f","ff"],tracking=.76,articulation=1)
        short = samples(a,"darkblack","stac",["stac"],tracking=.85,articulation=2)
        for z in releases:
            z["gain"] = -14
        zones = adjust(finger,-17) + adjust(picked,-17) + adjust(short,-17) + releases
        a.save("five-strings","bass","Black and Blue","Finger and pick switch between two five-string basses. Vintage selects short finger attacks.",0,
               CREDIT,CC0,SOURCE,[
                   preset("Black Five DI",technique=0,finish=0,tone=.52,drive=.06,comp=.18,blend=.17,output=.74),
                   preset("Blue Five Pick",technique=1,finish=2,tone=.64,drive=.17,comp=.24,blend=.42,output=.69),
                   preset("Black Five Mutes",technique=2,finish=1,tone=.34,drive=.28,comp=.38,blend=.77,output=.72),
                   preset("Round Five",technique=0,finish=1,tone=.25,drive=.17,comp=.42,blend=.75,output=.76),
                   preset("Blue Amp Grind",technique=1,finish=2,tone=.67,drive=.58,comp=.35,blend=.8,output=.62)],zones)
    if a.wants("black-ghosts"):
        ghost = samples(a,"darkblack","ghost",["p","f"],tracking=.76)
        a.save("black-ghosts","bass","Black Ghosts","Damped finger noises and ghost notes. Four alternates at each of two dynamics.",0,CREDIT,CC0,SOURCE,[
            preset("Ghost Five",technique=0,finish=1,drive=.13,comp=.25,tone=.57,blend=.25,output=.78),
            preset("Thumb Clicks",technique=2,finish=2,drive=.32,comp=.32,tone=.78,blend=.64,output=.72),
            preset("Muted Cab",technique=0,finish=0,drive=.36,comp=.46,tone=.31,blend=.84,output=.78)],adjust(ghost,-21))
    if a.wants("black-bridge"):
        behind = samples(a,"darkblack","btb",["btb"],tracking=.96)
        a.save("black-bridge","bass","Behind the Bridge","Short metallic accents from the string ends. Four takes on each sampled key.",2,
               CREDIT,CC0,SOURCE,[
                   preset("Bridge Taps",technique=2,drive=.06,tone=.53,comp=.26,blend=.21,output=.75),
                   preset("Chrome Rattle",technique=1,drive=.39,tone=.74,comp=.21,blend=.60,output=.72)],adjust(behind,-23))
