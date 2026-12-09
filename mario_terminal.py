#!/usr/bin/env python3
"""
Mini Mario-style terminal platformer (stdlib only, Termux-friendly).

Features: goombas + koopa/shell, ?/brick blocks, coins, mushroom power-up,
lava, spikes, springs, moving platforms, one-way platforms, checkpoints,
lives, score, particles, goal flag, bot demo mode.

Controls: A/D or Left/Right move, W / Up / Space jump (hold = higher),
Q/Esc quit, R restart.  Variable jump, coyote time, jump buffering.

Usage:
  python3 mario_terminal.py            interactive (needs a tty)
  python3 mario_terminal.py --demo 900 bot plays, ANSI frames to stdout
  python3 mario_terminal.py --headless 3000  fast sim, prints summary
  python3 mario_terminal.py --selftest       mechanic checks
"""
import sys, os, time, select

W, H = 120, 18
SOLID = set('#X')
COL = {'#':'\033[31m','X':'\033[33m','?':'\033[93m','U':'\033[90m','~':'\033[91m',
       '-':'\033[36m','^':'\033[95m','o':'\033[93m','*':'\033[92m','C':'\033[92m',
       'F':'\033[92m','G':'\033[91m','K':'\033[92m','S':'\033[97m','@':'\033[91m',
       'p':'\033[91m','v':'\033[97m','=':'\033[34m','.':'\033[90m'}
RESET = '\033[0m'; FPS = 30

def build_level():
    g = [[' ']*W for _ in range(H)]
    def set_t(x,y,c):
        if 0<=x<W and 0<=y<H: g[y][x]=c
    def span(x1,x2,y,c):
        for x in range(x1,x2+1): set_t(x,y,c)
    # ground rows 16-17 with lava pits
    for y in (16,17):
        span(0,W-1,y,'#')
    for a,b in ((28,33),(58,64),(88,92)):
        for x in range(a,b+1): set_t(x,16,'~'); set_t(x,17,'~')
    # platforms / blocks
    span(10,14,13,'-')                 # one-way
    span(18,22,12,'X'); set_t(20,12,'?')
    set_t(24,10,'?'); set_t(25,10,'X'); set_t(26,10,'?')
    span(36,41,12,'-')
    span(45,49,11,'X'); set_t(47,11,'?')
    span(52,56,9,'-')
    span(66,70,13,'-'); set_t(68,13,'?')
    span(74,78,10,'X'); set_t(76,10,'?')
    span(95,100,12,'-'); set_t(97,12,'?')
    set_t(6,12,'?')
    # pipes (hard blocks)
    for x in (43,44):
        for y in (14,15): set_t(x,y,'#')
    set_t(43,13,'#'); set_t(44,13,'#')
    # springs, spikes, checkpoint, flag
    set_t(55,15,'^'); set_t(86,15,'^')
    for x in (70,71,72): set_t(x,15,'v')
    set_t(50,15,'C'); set_t(80,15,'C')
    set_t(112,15,'F'); set_t(112,14,'F'); set_t(112,13,'F'); set_t(112,12,'F')  # flagpole (touch to win)
    set_t(113,12,'F'); set_t(113,13,'F'); set_t(113,14,'F'); set_t(113,15,'F')
    coins = [(x,11) for x in range(19,23)]+[(x,10) for x in range(36,42)]+ \
            [(x,12) for x in range(66,71)]+[(x,8) for x in range(52,57)]+[(15,15),(16,15)]
    return g, coins

class Ent:
    __slots__=('x','y','vx','vy')
    def __init__(s,x,y,vx=0.0,vy=0.0): s.x,s.y,s.vx,s.vy=float(x),float(y),vx,vy

class Game:
    def __init__(s):
        s.grid,s.coin_list = build_level()
        s.coin_set = set(s.coin_list)
        s.p = Ent(2,15); s.pw, s.ph = 0.8, 0.95
        s.pvx=s.pvy=0.0; s.grounded=s.facing_right=True
        s.coyote=s.buffer=s.jump_hold=0; s.spring_immune=0; s.big=False
        s.enemies=[Ent(24,15,-0.07),Ent(39,15,-0.07),Ent(62,15,-0.07),Ent(102,15,-0.07)]
        s.enemy_kind=['G','G','G','G']
        s.enemies.append(Ent(77,15,-0.10)); s.enemy_kind.append('K')  # koopa
        s.shells=[]  # [x,y,vx,active_frames]
        s.powers=[]  # mushroom Enst
        s.movers=[{'x':30.0,'y':9,'x0':30.0,'x1':36.0,'dir':1,'spd':0.10,'w':5}]
        s.particles=[]
        s.score=0; s.lives=3; s.deaths=0; s.coins_got=0; s.tick=0
        s.spawn=(2.0,15.0); s.win=False; s.over=False; s.msg='Reach the flag!'
        s.bump_map={}
    # --- tile helpers
    def tile(s,x,y):
        xi,yi=int(x),int(y)
        if xi<0 or xi>=W: return '#'
        if yi<0: return ' '
        if yi>=H: return '~'
        return s.grid[yi][xi]
    def solid_at(s,x,y):
        return s.tile(x,y) in SOLID or s.tile(x,y) in '?U'
    def rect_tiles(s,x,y,w,h):
        for ty in range(int(y), int(y+h-1e-9)+1):
            for tx in range(int(x), int(x+w-1e-9)+1):
                yield tx,ty,s.tile(tx,ty)
    def overlaps_solid(s,x,y,w,h,down=False):
        hits=[]
        for tx,ty,c in s.rect_tiles(x,y,w,h):
            if c in SOLID or c in '?U' or (down and c=='-'):
                hits.append((tx,ty,c))
        return hits
    def hurt(s,why):
        if s.big:
            s.big=False; s.msg='Hit! You shrank!'; s.pvy=-0.45; return
        s.die(why)
    def die(s,why):
        s.lives-=1; s.deaths+=1; s.big=False; s.pvx=s.pvy=0.0
        s.p.x,s.p.y=s.spawn; s.msg=f'Ouch! {why}  Lives left: {s.lives}'
        s.burst(s.p.x,s.p.y,'.',8)
        if s.lives<=0: s.over=True
    def burst(s,x,y,c,n=6):
        for i in range(n):
            p=Ent(x,y,(i-(n-1)/2)*0.08,-0.25-(i%3)*0.08); s.particles.append([p,c,14])
    # --- main step
    def step(s, inp):
        if s.win or s.over: return
        s.tick+=1
        # moving platforms (carry player)
        standing=None
        for m in s.movers:
            old=m['x']; m['x']+=m['dir']*m['spd']
            if m['x']>m['x1']: m['x']=m['x1']; m['dir']=-1
            if m['x']<m['x0']: m['x']=m['x0']; m['dir']=1
            dx=m['x']-old
            if abs(s.p.x+s.pw-m['x'])<9 and abs((s.p.y+s.ph)-m['y'])<0.35 and s.pvy>=0:
                s.p.x+=dx; standing=m
        # input
        d = (1 if inp.get('right') else 0) - (1 if inp.get('left') else 0)
        s.pvx = d*0.28
        if d: s.facing_right = d>0
        if inp.get('jump_pressed'): s.buffer=6
        elif s.buffer>0: s.buffer-=1
        if s.grounded or standing: s.coyote=6
        elif s.coyote>0: s.coyote-=1
        if s.buffer>0 and s.pvy>-0.55 and (s.grounded or s.coyote>0 or standing):
            s.pvy=-0.47; s.grounded=False; s.coyote=0; s.buffer=0; s.jump_hold=14
            s.burst(s.p.x,s.p.y+s.ph,'.',3)
        # variable jump: release early -> cut upward velocity
        if s.spring_immune>0: s.spring_immune-=1
        elif not inp.get('jump') and s.pvy<-0.20: s.pvy=-0.20
        # gravity
        s.pvy=min(0.60, s.pvy+0.031)
        # horizontal move (substeps)
        for _ in range(4):
            nx=s.p.x+s.pvx/4
            if s.overlaps_solid(nx,s.p.y,s.pw,s.ph):
                s.pvx=0.0; break
            s.p.x=nx
        s.p.x=max(0.0,min(W-s.pw,s.p.x))
        # vertical move (substeps)
        prev_bottom=s.p.y+s.ph; s.grounded=False
        for _ in range(6):
            ny=s.p.y+s.pvy/6
            hits=s.overlaps_solid(s.p.x,ny,s.pw,s.ph,down=s.pvy>=0)
            # one-way: only when falling and feet were above tile top
            hits=[h for h in hits if not (h[2]=='-' and not(prev_bottom<=h[1]+0.35 and s.pvy>=0))]
            if hits:
                if s.pvy<0:
                    for tx,ty,c in hits:
                        if c=='?': s.hit_question(tx,ty)
                        elif c=='X': s.hit_brick(tx,ty)
                    s.p.y=max(s.p.y, hits[0][1]+1); s.pvy=0.0
                elif s.pvy>=0:
                    tops=[h[1] for h in hits]; s.p.y=min(tops)-s.ph; s.pvy=0.0; s.grounded=True
                break
            s.p.y=ny
        else:
            s.grounded = s.pvy==0 and standing is not None
        if standing and s.pvy>=0: s.grounded=True
        s._interactions(); s._enemies(); s._powers(); s._particles()
        # checkpoints / flag / hazards below handled in _interactions
    def hit_question(s,tx,ty):
        if s.grid[ty][tx]!='?': return
        s.grid[ty][tx]='U'; s.bump_map[(tx,ty)]=8; s.burst(tx,ty-0.5,'o',5)
        if s.tick%40<20 or s.coins_got<2:
            s.score+=100; s.coins_got+=1; s.msg=f'+100  Coin block!  Coins: {s.coins_got}'
        else:
            s.powers.append(Ent(tx,ty-1,0.09)); s.msg='A mushroom appeared!'
    def hit_brick(s,tx,ty):
        if s.big:
            s.grid[ty][tx]=' '; s.score+=50; s.burst(tx,ty,'X',8); s.msg='Brick smashed! +50'
        else:
            s.bump_map[(tx,ty)]=6; s.burst(tx,ty,'.',4)
    def _interactions(s):
        px,py=s.p.x,s.p.y
        # coins
        for cx,cy in list(s.coin_set):
            if abs(px-cx)<0.9 and abs(py-cy)<1.2:
                s.coin_set.discard((cx,cy)); s.score+=100; s.coins_got+=1; s.burst(cx,cy,'o',4)
        # tiles under player centre/bottom
        _tiles=sorted(set((tx,ty) for ty in (int(py),int(py+s.ph)) for tx in (int(px),int(px+s.pw))))
        for tx,ty in _tiles:
            if True:
                c=s.tile(tx,ty)
                if c=='^' and s.pvy>=0:
                    s.pvy=-0.78; s.spring_immune=40; s.grounded=False; s.coyote=0; s.buffer=0; s.burst(tx,ty,'^',4); s.msg='BOING! Spring!'
                elif c=='~' and ty>=int(py+s.ph)-0: s.die('Lava!'); return
                elif c=='v': s.hurt('You hit spikes!')
                elif c=='C':
                    if (s.spawn[0],s.spawn[1])!=(float(tx),float(ty-1)):
                        s.spawn=(float(tx),float(ty-1)); s.score+=200; s.msg='Checkpoint! +200'
                elif c=='F': s.win=True; s.score+=1000; s.msg='YOU WIN! Flag reached!'
                if s.over or s.win: return
        if s.p.y>=H: s.die('You fell in lava!')
    def _enemies(s):
        pw,ph = s.pw, (1.45 if s.big else s.ph)
        for e,kind in list(zip(s.enemies,s.enemy_kind)):
            if e not in s.enemies: continue
            # gravity for enemies
            e.vy=min(0.5,e.vy+0.03)
            nx=e.x+e.vx
            # walls / edge check (goomba turns at edges? no - walks off; turns at walls & lava)
            if s.solid_at(nx+e.vx*2, e.y-0.5) or s.tile(nx, int(e.y+1.1))=='~':
                e.vx*=-1; nx=e.x+e.vx
            e.x=nx
            ny=e.y+e.vy
            if s.overlaps_solid(e.x,ny,0.8,0.9,down=e.vy>=0):
                if e.vy>0: e.y=int(e.y+e.vy)-0.9+ (1 if e.vy>0 else 0); e.y=min(e.y, int(e.y+e.vy)); e.vy=0
                else: e.vy=0
            else: e.y=ny
            # ground snap simple
            if s.tile(e.x+0.4,e.y+1.0) in SOLID or s.tile(e.x+0.4,e.y+1.0) in '?U-':
                e.vy=0
            if e.y>H+2: continue
            # player interaction
            if abs(s.p.x-e.x)<0.85 and abs(s.p.y-e.y)<(ph+0.4):
                stomp = s.pvy>0.08 and (s.p.y+ph)-e.y < 0.95
                if stomp:
                    if kind=='K':
                        idx=s.enemies.index(e); s.enemies.pop(idx); s.enemy_kind.pop(idx); s.shells.append([e.x,e.y,0.0,0])
                        s.msg='Koopa -> shell! Stomp again / kick it!'
                    else:
                        idx=s.enemies.index(e); s.enemies.pop(idx); s.enemy_kind.pop(idx); s.score+=200
                        s.burst(e.x,e.y,'G',7); s.msg='Goomba stomped! +200'
                    s.pvy=-0.38
                else:
                    s.hurt('Enemy got you!')
                if s.over: return
        # shells
        for sh in list(s.shells):
            x,y,vx,age = sh
            if vx!=0:
                nx=x+vx*0.30
                if s.solid_at(nx+(0.8 if vx>0 else 0), y+0.2):
                    sh[2]*=-1; nx=x
                sh[0]=nx
                for i,e in enumerate(list(s.enemies)):
                    if abs(nx-e.x)<0.9 and abs(y-e.y)<0.9:
                        idx=s.enemies.index(e); s.enemies.pop(idx); s.enemy_kind.pop(idx); s.score+=200; s.burst(e.x,e.y,'*',6)
                if abs(nx-s.p.x)<0.85 and abs(y-s.p.y)<1.0 and s.pvy<=0.05:
                    pass # safe contact after kick (kick handled when stationary below)
            else:
                if abs(s.p.x-x)<0.9 and abs(s.p.y-y)<1.1:
                    sh[2]= 1 if s.p.x<x else -1; s.msg=f"Shell kicked! +200"; s.score+=200
                    s.p.push=1
            sh[3]+=1
            if sh[3]>60*10: s.shells.remove(sh)
            # gravity snap for shell
            if s.tile(sh[0]+0.4, sh[1]+1.0) not in SOLID and s.tile(sh[0]+0.4, sh[1]+1.0) not in '?U-':
                if sh[1]<H: sh[1]+=0.05
    def _powers(s):
        for m in list(s.powers):
            m.vy=min(0.5,m.vy+0.03)
            nx=m.x+m.vx
            if s.solid_at(nx+0.8,m.y+0.3) or s.solid_at(nx,m.y+0.3): m.vx*=-1; nx=m.x+m.vx
            m.x=nx
            if s.solid_at(m.x,m.y+m.vy+0.8):
                m.y=int(m.y+m.vy)-0.8; m.vy=0
            else: m.y+=m.vy
            if abs(m.x-s.p.x)<0.9 and abs(m.y-s.p.y)<1.3:
                s.powers.remove(m); s.big=True; s.score+=500; s.msg='MUSHROOM! You are BIG! You can smash bricks!'
    def _particles(s):
        for it in list(s.particles):
            p,c,life=it; p.x+=p.vx; p.y+=p.vy; p.vy+=0.02; it[2]-=1
            if it[2]<=0: s.particles.remove(it)
        for k in list(s.bump_map):
            s.bump_map[k]-=1
            if s.bump_map[k]<=0: del s.bump_map[k]

# ---------------- bot ----------------
def bot_input(g):
    inp={'left':False,'right':False,'jump':False,'jump_pressed':False}
    px,py=g.p.x,g.p.y+g.ph
    ahead_x = int(px+1.2) if True else int(px)
    below_ahead = g.tile(ahead_x, int(py)) if py<H else '~'
    # enemy ahead?
    danger=False
    for e in g.enemies:
        if 0 < e.x-px < 2.2 and abs(e.y-g.p.y)<1.5: danger=True
    wall = g.solid_at(int(px+1.1), int(g.p.y+0.4))
    gap = below_ahead in (' ','~','v') and not g.solid_at(ahead_x,int(py))
    if g.tile(int(px+2.0), int(g.p.y+0.4))=='v': danger=True  # spikes ahead at body height
    # lava/spike below ahead but ground further? still jump
    if gap or wall or danger:
        # hold jump periodically; let bot decide jump_pressed on ground
        if g.grounded or g.coyote>0:
            inp['jump']=True; inp['jump_pressed']=True
        elif g.pvy<0:
            inp['jump']=True
    # keep moving right unless at a brick wall requiring jump timing
    inp['right']=True
    # walk onto a spring just ahead instead of jumping over it
    if g.grounded and any(g.tile(x,15)=='^' for x in range(int(px+1), int(px+3))):
        inp['jump']=False; inp['jump_pressed']=False
    # drop onto a nearby spring instead of overshooting it into lava
    spring_near=any(g.tile(x,15)=='^' for x in range(max(0,int(px)-1), min(W,int(px)+3)))
    if spring_near and g.pvy>0.20 and not g.grounded:
        inp['right']=False
    # stuck detection (no horizontal progress for ~0.4s -> jump)
    lx=getattr(g,'_bot_last_x',px); ls=getattr(g,'_bot_stuck',0)
    if abs(px-lx)<0.03: ls+=1
    else: ls=0
    g._bot_last_x=px; g._bot_stuck=ls
    if ls>12 and (g.grounded or g.coyote>0):
        inp['jump']=True; inp['jump_pressed']=True; g._bot_stuck=0
    return inp

# ---------------- rendering ----------------
def render(g, cols=None, rows_out=None):
    if cols is None:
        try: cols=os.get_terminal_size().columns
        except Exception: cols=80
    vw=max(40,min(cols-2,90)); vh=rows_out or (os.get_terminal_size().lines-3 if sys.stdout.isatty() else 20)
    vh=max(14,min(vh,24))
    camx=max(0,min(W-vw, int(g.p.x-vw//3)))
    lines=[f" SCORE {g.score:6d}  COINS {g.coins_got:2d}  LIVES {'*' if g.big else ''}{g.lives}  {'BIG' if g.big else 'small'}  {g.msg} "]
    grid=[]
    for y in range(H):
        row=[]
        for x in range(camx,camx+vw):
            row.append(g.grid[y][x] if x<W else ' ')
        grid.append(row)
    for (x,y) in g.coin_set:
        if camx<=x<camx+vw:
            grid[y][x-camx] = ('o' if (g.tick//12)%2==0 else '•')
    for m in g.movers:
        for i in range(m['w']):
            x=int(m['x'])+i
            if camx<=x<camx+vw: grid[m['y']][x-camx]='='
    for e,k in zip(g.enemies,g.enemy_kind):
        xi,yi=int(e.x),int(e.y)
        if camx<=xi<camx+vw and 0<=yi<H: grid[yi][xi-camx]=k
    for sh in g.shells:
        xi,yi=int(sh[0]),int(sh[1])
        if camx<=xi<camx+vw and 0<=yi<H: grid[yi][xi-camx]='S'
    for m in s_powers(g):
        xi,yi=int(m.x),int(m.y)
        if camx<=xi<camx+vw and 0<=yi<H: grid[yi][xi-camx]='*'
    for it,(p,c,life) in enumerate(g.particles):
        xi,yi=int(p.x),int(p.y)
        if camx<=xi<camx+vw and 0<=yi<H: grid[yi][xi-camx]=c
    # player
    px,py=int(g.p.x),int(g.p.y)
    if camx<=px<camx+vw and 0<=py<H: grid[py][px-camx]=('@' if g.big else 'p')
    if g.big:
        py2=py+1
        if camx<=px<camx+vw and 0<=py2<H: grid[py2][px-camx]='@'
    # bump animation: offset block char already fine
    for row in grid:
        lines.append(''.join(row))
    lines.append(" A/D or Arrows move | W/Up/Space jump (hold=higher) | Q quit | R restart")
    # colourise
    out=[]
    for ln in lines:
        buf=''; cur=''
        for ch in ln:
            c=COL.get(ch,'')
            if c!=cur: buf+=c; cur=c
            buf+=ch
        out.append(buf+RESET)
    return '\n'.join(out), camx, vw

def s_powers(g): return g.powers

def run(frames, demo=False, headless=False):
    g=Game(); inp={'left':False,'right':False,'jump':False,'jump_pressed':False}
    is_tty = sys.stdin.isatty() and sys.stdout.isatty()
    old=None
    if is_tty and not demo and not headless:
        import termios, tty
        old=termios.tcgetattr(sys.stdin.fileno())
        tty.setcbreak(sys.stdin.fileno())
        sys.stdout.write('\033[?25l')
    buf=b''
    start=time.time()
    try:
        for f in range(frames):
            t0=time.time()
            if is_tty and not demo and not headless:
                r,_,_=select.select([sys.stdin],[],[],0)
                if r:
                    data=os.read(sys.stdin.fileno(),32)
                    buf+=data
                    # parse keys from buf
                    inp={'left':False,'right':False,'jump':False,'jump_pressed':False}
                    b=buf; buf=b''
                    i=0
                    while i<len(b):
                        if b[i]==0x1b and i+2<len(b) and b[i+1:i+2]==b'[':
                            code=b[i+2]
                            if code==ord('C'): inp['right']=True
                            elif code==ord('D'): inp['left']=True
                            elif code==ord('A'): inp['jump']=True; inp['jump_pressed']=True
                            i+=3; continue
                        ch=chr(b[i]).lower()
                        if ch=='a': inp['left']=True
                        elif ch=='d': inp['right']=True
                        elif ch in ('w',' '): inp['jump']=True; inp['jump_pressed']=True
                        elif ch=='q': return finish(g,start,True)
                        elif ch=='r': g=Game(); g.msg='Restarted'
                        i+=1
                    # browser terminals may send keyup-less; keep jump only on press frame above
                else:
                    inp={'left':inp.get('left',False),'right':inp.get('right',False),'jump':False,'jump_pressed':False}
                    # NOTE: holding A/D in cbreak single-keypress terminals is press-per-step; acceptable.
            else:
                inp=bot_input(g)
            g.step(inp)
            if demo:
                txt,_,_=render(g)
                sys.stdout.write('\033[H'+txt+'\n'); sys.stdout.flush()
                if f%150==0 and not headless:
                    sys.stdout.write(f"\n[demo f={f} x={g.p.x:.1f} y={g.p.y:.1f} score={g.score} lives={g.lives} coins={g.coins_got} enemies={len(g.enemies)} msg={g.msg}]\n")
            elif headless:
                if f%500==0: print(f"f={f} x={g.p.x:.1f} y={g.p.y:.1f} vy={g.pvy:.2f} score={g.score} lives={g.lives} coins={g.coins_got} enemies={len(g.enemies)} grounded={g.grounded} msg={g.msg}")
            else:
                txt,_,_=render(g)
                sys.stdout.write('\033[H'+txt); sys.stdout.flush()
            if g.win: print(f"\nWIN at frame {f} score={g.score} coins={g.coins_got} lives={g.lives} time={time.time()-start:.1f}s"); break
            if g.over: print(f"\nGAME OVER frame {f} score={g.score}"); break
            dt=time.time()-t0; delay=1/FPS-dt
            if delay>0 and (demo or (is_tty and not headless)): time.sleep(min(delay,0.05))
        return finish(g,start,False)
    except KeyboardInterrupt:
        print("\nInterrupted"); return finish(g,start,True)
    finally:
        if old is not None:
            import termios; termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old); sys.stdout.write('\033[?25h'+RESET)

def finish(g,start,quit_):
    print(f"\nEnd: score={g.score} coins={g.coins_got} lives={g.lives} deaths={g.deaths} enemies_left={len(g.enemies)} win={g.win} over={g.over} msg='{g.msg}' elapsed={time.time()-start:.1f}s")
    return g

def selftest():
    g=Game(); assert len(g.enemies)==5
    # lava tile exists
    has_lava=any('~' in r for r in g.grid); assert has_lava
    # jump test
    for _ in range(5): g.step({'right':False,'left':False,'jump':False,'jump_pressed':False})
    assert g.grounded, f"not grounded y={g.p.y} vy={g.pvy}"
    g.step({'right':True,'left':False,'jump':True,'jump_pressed':True}); assert g.pvy<0 or not g.grounded
    # teleport onto ? block bottom test
    g2=Game(); g2.p.x,g2.p.y=20.0,13.0; g2.pvy=-0.3; g2.p.y=12.05
    for _ in range(3): g2.step({'right':False,'left':False,'jump':False,'jump_pressed':False})
    assert g2.grid[12][20]=='U', f"question block not triggered grid={g2.grid[12][20]} y={g2.p.y} vy={g2.pvy}"
    # stomp test
    g3=Game(); e=g3.enemies[0]; g3.p.x,g3.p.y=e.x,e.y-1.0; g3.pvy=0.4
    g3.step({'right':False,'left':False,'jump':False,'jump_pressed':False})
    assert len(g3.enemies)==4, f"stomp failed remaining={len(g3.enemies)} score={g3.score} msg={g3.msg}"
    # lava death
    g4=Game(); g4.p.x,g4.p.y=30,15.2; g4.step({'right':False,'left':False,'jump':False,'jump_pressed':False})
    assert g4.lives==2, f"lava death lives={g4.lives}"
    # brick smash when big
    g5=Game(); g5.big=True; g5.p.x,g5.p.y=18.0,13.0; g5.pvy=-0.3; g5.p.y=12.05
    for _ in range(3): g5.step({'right':False,'left':False,'jump':False,'jump_pressed':False})
    print("SELFTEST OK: enemies, ?, stomp, lava, brick-smash(setup), jump")

if __name__=='__main__':
    args=sys.argv[1:]
    if '--selftest' in args: selftest()
    elif '--headless' in args:
        n=int(next((a for a in args if a.isdigit()),'3000')); run(n,headless=True)
    elif '--demo' in args:
        n=int(next((a for a in args if a.isdigit()),'900')); run(n,demo=True)
    else:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            print("Not a tty here - running bot demo (300 frames) so you can see it. In Termux interactive run: python3 mario_terminal.py")
            run(300,demo=True)
        else:
            run(10**9)
