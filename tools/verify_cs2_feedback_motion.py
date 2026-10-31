"""Native Windows GPU FBO visual/performance probe, without showing a window.

No Steam/game access, audio playback, input synthesis, camera or transports.
This verifies renderer work, not whole-client/video frame rate or audible sound.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
import types

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]


def run(out):
    os.environ.update(QT_QPA_PLATFORM='windows',POLAR_DISABLE_MEDIA_PRELOAD='1',POLAR_DISABLE_LOCAL_CAPTURE='1')
    from PySide6.QtCore import QPointF,QRectF,Qt
    from PySide6.QtGui import QColor,QOffscreenSurface,QOpenGLContext,QPainter,QSurfaceFormat
    from PySide6.QtOpenGL import QOpenGLFramebufferObject,QOpenGLPaintDevice
    from PySide6.QtWidgets import QApplication
    from rm_client.ui.cs2_assets import Cs2Assets
    from rm_client.ui.cs2_kill_feedback import Cs2KillFeedback
    from rm_client.ui.cs2_scoreboard import Cs2ScoreboardRenderer
    from rm_client.ui.top_match_bar import TopMatchBarRenderer,TopMatchBarOptions
    from rm_client.kill_fx import TriggerContext
    from test_cs2_tab_scoreboard import frame
    app=QApplication.instance() or QApplication([])
    fmt=QSurfaceFormat();fmt.setVersion(2,0)
    ctx=QOpenGLContext();ctx.setFormat(fmt)
    assert ctx.create(),'native GL context creation failed'
    surface=QOffscreenSurface();surface.setFormat(ctx.format());surface.create()
    assert surface.isValid() and ctx.makeCurrent(surface),'native GL surface unavailable'
    GL=ctx.functions()
    value=GL.glGetString(0x1F01)  # GL_RENDERER, via Qt's bundled GL bindings.
    gpu=value if isinstance(value,str) else bytes(value).decode()
    assert not any(x in gpu.lower() for x in ('software','llvmpipe','gdi generic')),gpu
    out.mkdir(parents=True,exist_ok=False)
    assets=Cs2Assets(ROOT/'assets/cs2_ui_pack');assert assets.available,assets.error
    report={'scope':'Windows native GPU FBO, no window/input/audio; not whole-client FPS',
            'renderer':gpu,'cases':[]}
    def context(combo,at):return TriggerContext('HEADSHOT' if combo==2 else 'NORMAL',combo,101,'robot',1,0,(),at)
    def draw_surface(width,height,at,path=None):
        target=QOpenGLFramebufferObject(width,height);assert target.isValid() and target.bind()
        device=QOpenGLPaintDevice(width,height);p=QPainter(device)
        try:
            p.fillRect(QRectF(0,0,width,height),QColor('#29383f'))
            board=Cs2ScoreboardRenderer();data=frame()
            board.paint(p,width,height,QRectF(0,0,520,380),data,1.,chinese=True,season=2026,
                        mode='RMUC7v7',now=10.)
            a,b,*rest=data.left.cards
            data=replace(data,left=replace(data.left,cards=(replace(a,kills=2),replace(b,health=0,life=type(b.life).DEAD),*rest)))
            p.fillRect(QRectF(0,0,width,height),QColor('#29383f'))
            board.paint(p,width,height,QRectF(0,0,520,380),data,1.,chinese=True,season=2026,
                        mode='RMUC7v7',now=at)
            strip=TopMatchBarRenderer(assets)
            strip.paint(p,data,width,now=at,options=TopMatchBarOptions(scale=.8,reduced_motion=False))
            fan=Cs2KillFeedback(assets)
            for i in range(1,7):fan.trigger(context(i,10+i*.06),10+i*.06)
            fan.draw(p,QPointF(width*.5,height*.91),at,max(.65,min(1.2,height/1080)))
        finally:p.end()
        GL.glFinish();image=target.toImage()
        assert not image.isNull() and (image.width(),image.height())==(width,height)
        if path is not None:assert image.save(str(path))
        target.release()
    for width,height in ((1280,720),(1600,900),(1920,1080),(2560,1440)):
        draw_surface(width,height,10.43,out/f'feedback_{width}x{height}.png')
        report['cases'].append([width,height])

    # Load the exact main/HEAD predecessor in an isolated Python module. It
    # shares only immutable assets, not mutable animation state or new code.
    code=subprocess.check_output(['git','show','HEAD:rm_client/ui/cs2_kill_feedback.py'],cwd=ROOT).decode('utf8')
    before=types.ModuleType('rm_client.ui._cs2_feedback_before');before.__package__='rm_client.ui'
    exec(compile(code,'HEAD:cs2_kill_feedback.py','exec'),before.__dict__)
    target=QOpenGLFramebufferObject(2560,1440);assert target.bind()
    device=QOpenGLPaintDevice(2560,1440)
    for label,cls in (('before',before.Cs2KillFeedback),('after',Cs2KillFeedback)):
        fan=cls(assets)
        for i in range(1,6):fan.trigger(context(i,10+i*.02),10+i*.02)
        samples=[]
        for i in range(260):
            at=10.1+(i%48)/120
            started=time.perf_counter();p=QPainter(device)
            p.fillRect(QRectF(0,0,2560,1440),QColor('#29383f'))
            fan.draw(p,QPointF(1280,1250),at,1.2);p.end();GL.glFinish()
            if i>=20:samples.append((time.perf_counter()-started)*1000)
        ordered=sorted(samples)
        report[label]={'samples':len(samples),'median_ms':statistics.median(samples),
                       'p95_ms':ordered[int(.95*(len(ordered)-1))]}
    target.release();ctx.doneCurrent()
    report['result']='PASS'
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    run(parser.parse_args().out)
