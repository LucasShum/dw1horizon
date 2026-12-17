"""Our own pictures on the two title images and their wide-mode side strips (tools/title_stamp.py), and the rebirth scene's
four new eggs in the egg texture (tools/egg_art.py, patch 0334): artwork drawn
into the player's own images; and the banners of the twenty cups after the original's (tools/cup_banners.py), ours from
the first pixel. Field UI artwork belongs to localize."""
NAME = 'title'
DESCRIPTION = 'Title and egg artwork'
AFTER = ()
FILES = ('ETCNA/TITLE256.TIM', 'ETCNA/TITLE2.TIM')
SIDE_FILES = ('ETCNA/TITLEW1.TIM', 'ETCNA/TITLEW2.TIM')      # new files: the wide picture's strips (main.c modTitleSidesLoad)
EGG_FILES = ('ETCDAT/TAMA.TIM',)
CUP_BANNERS = 'STDDAT/GRADE/NEWCUPS.BIN'


def outputs(ctx):
    return [(f'title/{f}', f) for f in FILES + SIDE_FILES + EGG_FILES + (CUP_BANNERS,)]


def build(ctx):
    ctx.run('tools/title_stamp.py', [ctx.path('title')])
    ctx.run('tools/egg_art.py', [ctx.path('title')])
    ctx.run('tools/cup_banners.py', ['build', ctx.path('title', CUP_BANNERS)])
