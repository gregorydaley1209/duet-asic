"""Builds index.html: page.html + engine.js + the assembled I2C program."""
import json,pathlib,sys
D=pathlib.Path(__file__).parent; sys.path.insert(0,str(D.parent/'sw'))
from duet.asm import load
p=load('i2c'); h=(D/'page.html').read_text().replace('/*ENGINE*/',(D/'engine.js').read_text().strip())
h=h.replace('/*PROGRAM*/','{words:'+json.dumps(p['words'])+f",od:{p['od']},src:"+json.dumps(p['src'])+'}')
(D/'index.html').write_text('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n'+h)
