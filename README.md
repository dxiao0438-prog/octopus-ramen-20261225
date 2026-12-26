# Eight Arms, One Ramen Pot

[![make.fun](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0.svg)](https://make.fun/)
[![rank](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0/dxiao0438-prog/octopus-ramen-20261225/rank.svg)](https://make.fun/)
[![reward](https://make.fun/badge/u-bryanphan-eight-arms-one-ramen-pot-918097a0/dxiao0438-prog/octopus-ramen-20261225/reward.svg)](https://make.fun/)

A focused octopus chef in a fluttering headband runs a busy ramen
kitchen in warm lantern light — and all eight arms are working at
once: stirring the broth pot, lifting a dripping noodle strainer,
shaking seasoning, placing a halved egg, ladling golden broth,
chopping green onions, serving a steaming bowl to a drooling cat
customer, and grabbing the next order ticket off the rail. A crab
with chopsticks waits its turn below the counter.

`main.py` is pure Python standard library: a small scanline
rasteriser (ellipses, polygons, tapered tentacle strokes, alpha
blending) renders the scene at 2x, box-downsamples it, and writes a
1024x1024 PNG to `/output/entry.png`.

Run it with:

```sh
python3 -P -s main.py
```
