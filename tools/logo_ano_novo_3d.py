"""Logo "Ano Novo de Ofertas" da loja: desenho próprio, feito no Blender (bpy). Precisa da fonte Lilita One (livre, OFL) em lilita-one.ttf, ao lado. Uso: python logo_ano_novo_3d.py SAIDA.png LARGURA AMOSTRAS"""
import bpy, math, random, sys
from mathutils import Vector
OUT,W,SAMPLES=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
bpy.ops.wm.read_factory_settings(use_empty=True)
S=bpy.context.scene; random.seed(7)
def mat(name,color,metal=0.,rough=.3,emit=0.,coat=0.):
    m=bpy.data.materials.new(name); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value=(*color,1); b.inputs['Metallic'].default_value=metal; b.inputs['Roughness'].default_value=rough; b.inputs['Coat Weight'].default_value=coat
    if emit: b.inputs['Emission Color'].default_value=(*color,1); b.inputs['Emission Strength'].default_value=emit
    return m
GOLD=mat('ouro',(1,.56,.09),1,.2); DEEP=mat('ouro2',(.72,.30,.03),1,.3); WHITE=mat('branco',(.95,.94,.92),0,.25,coat=1)
DARK=mat('vinho',(.075,.006,.012),0,.6); RED=mat('faixa',(.55,.01,.015),0,.3,coat=1); SPARK=mat('fogo',(1,.66,.2),.9,.25,.5); SILVER=mat('prata',(.9,.9,.92),1,.2)
def put(o,m): S.collection.objects.link(o); o.data.materials.append(m); return o
def letter(c,font,size,x,y,z,rot,m,depth,bevel,offset=0.):
    d=bpy.data.curves.new(c,'FONT'); d.body=c; d.font=font; d.size=size; d.align_x='CENTER'; d.extrude=depth; d.bevel_depth=bevel; d.bevel_resolution=8; d.offset=offset; d.resolution_u=16
    o=put(bpy.data.objects.new(c,d),m); o.location=(x,y,z); o.rotation_euler=(0,0,rot); return o
def width(text,font,size):
    d=bpy.data.curves.new('w','FONT'); d.body=text; d.font=font; d.size=size; o=bpy.data.objects.new('w',d); S.collection.objects.link(o); bpy.context.view_layer.update(); w=o.dimensions.x; bpy.data.objects.remove(o); return w
def line(text,font,size,y,z,front,back,depth,bevel,gap,arc=0.,rim=.07):
    """Letra por letra, para abrir em arco; atrás de cada uma, a mesma mais grossa."""
    ws=[width(c,font,size) for c in text]; space=size*.24
    total=sum(space if c==' ' else w for c,w in zip(text,ws))+gap*(len(text)-1); x=-total/2
    for c,w in zip(text,ws):
        w=space if c==' ' else w; cx=x+w/2; x+=w+gap
        if c==' ': continue
        dy=-arc*cx*cx; rot=-2*arc*cx
        letter(c,font,size,cx,y+dy,z,rot,front,depth,bevel)
        letter(c,font,size,cx,y+dy,z-depth-.10,rot,back,depth,.03,rim)
L=bpy.data.fonts.load(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'lilita-one.ttf'))
# Disco e aros
def disc(r,z,h,m,bev=.06):
    bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=h,location=(0,0,z),vertices=200); o=bpy.context.object; o.data.materials.append(m)
    b=o.modifiers.new('b','BEVEL'); b.width=bev; b.segments=6; b.limit_method='ANGLE'; bpy.ops.object.shade_smooth_by_angle(); return o
def ring(r,t,z,m):
    bpy.ops.mesh.primitive_torus_add(major_radius=r,minor_radius=t,location=(0,0,z),major_segments=220,minor_segments=32); o=bpy.context.object; o.data.materials.append(m); bpy.ops.object.shade_smooth()
disc(2.95,-.75,.35,DARK); ring(2.95,.17,-.6,GOLD); ring(2.62,.045,-.55,GOLD)
for i in range(44):  # luzinhas em volta
    a=i*math.tau/44; bpy.ops.mesh.primitive_uv_sphere_add(radius=.055,location=(2.79*math.cos(a),2.79*math.sin(a),-.53)); o=bpy.context.object; o.data.materials.append(SPARK if i%2 else SILVER); bpy.ops.object.shade_smooth()
def star(x,y,z,r,m,rot=0.,inner=.42,points=5,h=.05):
    c=bpy.data.curves.new('e','CURVE'); c.dimensions='2D'; c.fill_mode='BOTH'; c.extrude=h; c.bevel_depth=r*.10; c.bevel_resolution=4
    s=c.splines.new('POLY'); s.points.add(points*2-1); s.use_cyclic_u=True
    for i in range(points*2):
        a=rot+math.pi/2+i*math.pi/points; q=r if i%2==0 else r*inner; s.points[i].co=(q*math.cos(a),q*math.sin(a),0,1)
    o=put(bpy.data.objects.new('e',c),m); o.location=(x,y,z); return o
def tube(points,r,m,taper=True):
    c=bpy.data.curves.new('t','CURVE'); c.dimensions='3D'; c.bevel_depth=r; c.bevel_resolution=4; s=c.splines.new('POLY'); s.points.add(len(points)-1)
    for i,p in enumerate(points): s.points[i].co=(*p,1); s.points[i].radius=(.15+i/(len(points)-1)) if taper else 1
    put(bpy.data.objects.new('t',c),m)
def burst(x,y,z,r,n,m):
    for i in range(n):
        a=i*math.tau/n+.1; k=r*(1 if i%2 else .72); pts=[(x+k*t*math.cos(a),y+k*t*math.sin(a)-.10*r*t*t,z) for t in (.18,.35,.5,.65,.8,1)]
        tube(pts,.022,m); bpy.ops.mesh.primitive_uv_sphere_add(radius=.05 if i%2 else .035,location=pts[-1]); o=bpy.context.object; o.data.materials.append(m); bpy.ops.object.shade_smooth()
burst(-2.55,1.95,-.95,1.25,26,SPARK); burst(2.6,1.9,-.95,1.3,26,SPARK); burst(0,1.75,-.50,.72,22,SPARK)
# Letras
line('ANO',L,1.95,.42,.25,GOLD,DARK,.16,.055,.15,.025,.07)
line('NOVO',L,2.08,-1.26,.45,GOLD,DARK,.18,.06,.14,.018,.075)
# Faixa
def ribbon(x0,x1,yc,h,z,m,arc,n=60,cut=0.):
    v=[];f=[]
    for i in range(n+1):
        x=x0+(x1-x0)*i/n; y=yc-arc*x*x
        v+=[(x,y-h/2,z),(x,y+h/2,z)]
        if i: k=2*i; f.append((k-2,k,k+1,k-1))
    me=bpy.data.meshes.new('f'); me.from_pydata(v,[],f); o=put(bpy.data.objects.new('f',me),m); s=o.modifiers.new('s','SOLIDIFY'); s.thickness=.12; b=o.modifiers.new('b','BEVEL'); b.width=.03; b.segments=4; return o
ARC=.012
for s in(-1,1):  # pontas dobradas
    c=bpy.data.curves.new('p','CURVE'); c.dimensions='2D'; c.fill_mode='BOTH'; c.extrude=.05; c.bevel_depth=.02; p=c.splines.new('POLY'); q=[(2.1,-2.20),(3.35,-2.38),(3.02,-2.00),(3.3,-1.66),(2.1,-1.50)]; p.points.add(4); p.use_cyclic_u=True
    for i,(x,y) in enumerate(q): p.points[i].co=(s*x,y-.18,0,1)
    o=put(bpy.data.objects.new('p',c),mat('dobra',(.26,.004,.008),0,.35,coat=1)); o.location=(0,0,.15)
ribbon(-2.62,2.62,-2.02,.98,.62,DEEP,ARC); ribbon(-2.56,2.56,-2.02,.84,.68,RED,ARC)
line('DE OFERTAS',L,.80,-2.28,.80,WHITE,DARK,.05,.012,.085,ARC,.02)
# Estrelas e confete
for x,y,r,t in((-2.05,.95,.27,.3),(2.1,.98,.30,-.3),(-1.55,1.75,.15,.1),(1.6,1.72,.17,-.2),(0,2.5,.34,0)): star(x,y,-.2,r,GOLD,t)
for i in range(70):
    a=random.uniform(0,math.tau); r=random.uniform(2.9,3.75); x,y=r*math.cos(a),r*.92*math.sin(a)
    if y<-2.9: continue
    bpy.ops.mesh.primitive_plane_add(size=random.uniform(.06,.15),location=(x,y,random.uniform(-.6,.6)),rotation=[random.uniform(-.9,.9) for _ in range(2)]+[random.uniform(0,6)]); o=bpy.context.object; o.scale.y=random.uniform(.5,1); o.data.materials.append(random.choice([GOLD,GOLD,SPARK,SILVER,RED]))
# Luz: caixas grandes, para o ouro ter o que refletir
def area(loc,size,power,color=(1,1,1),sy=None):
    d=bpy.data.lights.new('l','AREA'); d.shape='RECTANGLE'; d.size=size; d.size_y=sy or size; d.energy=power; d.color=color; o=bpy.data.objects.new('l',d); S.collection.objects.link(o); o.location=loc; o.rotation_euler=(-Vector(loc)).to_track_quat('-Z','Y').to_euler()
area((0,6,6),8,620,(1,.97,.9),2.5); area((-7,1,5),2,330,(1,.93,.8),8); area((7,0,4),1.6,280,(1,.85,.65),8); area((0,-6,5),7,130,(1,.8,.6),1.2); area((0,1,13),3,160)
w=bpy.data.worlds.new('w'); S.world=w; w.use_nodes=True; n=w.node_tree; bg=n.nodes['Background']; bg.inputs[1].default_value=.75
tc=n.nodes.new('ShaderNodeTexCoord'); sp=n.nodes.new('ShaderNodeSeparateXYZ'); cr=n.nodes.new('ShaderNodeValToRGB'); mp=n.nodes.new('ShaderNodeMapRange'); mp.inputs[1].default_value=-1
n.links.new(tc.outputs['Generated'],sp.inputs[0]); n.links.new(sp.outputs['Y'],mp.inputs[0]); n.links.new(mp.outputs[0],cr.inputs[0]); n.links.new(cr.outputs[0],bg.inputs[0])
e=cr.color_ramp.elements; e[0].position=0; e[0].color=(.10,.05,.02,1); e[1].position=1; e[1].color=(1,.96,.88,1)
for p,c in((.40,(.55,.36,.18,1)),(.50,(.12,.07,.03,1)),(.60,(.9,.8,.62,1))): k=e.new(p); k.color=c
cd=bpy.data.cameras.new('c'); cam=bpy.data.objects.new('c',cd); S.collection.objects.link(cam); cam.location=(0,-2.6,17); cam.rotation_euler=(Vector((0,-.12,0))-cam.location).to_track_quat('-Z','Y').to_euler(); cd.lens=50; cd.sensor_width=36; cd.angle=math.radians(25.6); S.camera=cam
S.render.engine='CYCLES'; S.cycles.device='CPU'; S.cycles.samples=SAMPLES; S.cycles.use_denoising=True; S.render.film_transparent=True; S.render.resolution_x=W; S.render.resolution_y=int(W*.97)
S.view_settings.view_transform='Standard'; S.render.image_settings.file_format='PNG'; S.render.image_settings.color_mode='RGBA'; S.render.filepath=OUT
bpy.ops.render.render(write_still=True)
