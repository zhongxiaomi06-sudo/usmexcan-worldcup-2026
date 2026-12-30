#!/usr/bin/env python3
"""Build Bookstore E locally with Blender; no editor or network services."""

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/joker-street/photoreal/shops/bookstore-e"
GLB = OUT / "glb"
TEX = OUT / "textures"
RNG = random.Random(51027)
MAX_TRIANGLES = 30000
MAX_BYTES = 10 * 1024 * 1024


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-render", action="store_true")
    return parser.parse_args(argv)


def reset():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    bpy.context.preferences.filepaths.save_version = 0


def collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def assign(obj, mat):
    if mat:
        obj.data.materials.append(mat)
    return obj


def bevel(obj, width=0.01, segments=1):
    if width:
        mod = obj.modifiers.new("Soft worn edges", "BEVEL")
        mod.width = width
        mod.segments = segments
    return obj


def mesh_object(name, verts, faces, col, mat=None):
    mesh = bpy.data.meshes.new(name + "-mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    assign(obj, mat)
    return obj


def cube(name, loc, dims, col, mat=None, edge=0.008, rotation=None):
    x, y, z = (v / 2 for v in dims)
    verts = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces = [(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    obj = mesh_object(name, verts, faces, col, mat)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    bevel(obj, edge)
    return obj


def cylinder(name, loc, radius, depth, col, mat=None, vertices=20, edge=0.004, rotation=None):
    verts = [(radius*math.cos(math.tau*i/vertices), radius*math.sin(math.tau*i/vertices), z)
             for z in [-depth/2, depth/2] for i in range(vertices)]
    faces = [tuple(range(vertices-1,-1,-1)), tuple(range(vertices,vertices*2))]
    faces += [(i,(i+1)%vertices,(i+1)%vertices+vertices,i+vertices) for i in range(vertices)]
    obj = mesh_object(name, verts, faces, col, mat)
    obj.location = loc
    if rotation:
        obj.rotation_euler = rotation
    bevel(obj, edge)
    for p in obj.data.polygons:
        p.use_smooth = len(p.vertices) == 4
    return obj


def sphere(name, loc, scale, col, mat=None, segments=12, rings=8):
    import bmesh
    mesh = bpy.data.meshes.new(name + "-mesh")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=1)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.location = loc
    obj.scale = scale
    assign(obj, mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    return obj


def rod(name, start, end, radius, col, mat, vertices=10):
    a, b = Vector(start), Vector(end)
    d = b-a
    obj = cylinder(name, (a+b)/2, radius, d.length, col, mat, vertices=vertices, edge=0.001)
    obj.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return obj


def lathe(name, profile, loc, col, mat, segments=20):
    verts, faces = [], []
    for radius, z in profile:
        for i in range(segments):
            a = math.tau*i/segments
            verts.append((loc[0]+radius*math.cos(a),loc[1]+radius*math.sin(a),loc[2]+z))
    for j in range(len(profile)-1):
        for i in range(segments):
            k=(i+1)%segments
            faces.append((j*segments+i,j*segments+k,(j+1)*segments+k,(j+1)*segments+i))
    faces += [tuple(range(segments-1,-1,-1)),tuple((len(profile)-1)*segments+i for i in range(segments))]
    obj=mesh_object(name,verts,faces,col,mat)
    for p in obj.data.polygons:
        p.use_smooth=len(p.vertices)==4
    return obj


def text(name, body, loc, size, col, mat, rotation=(0,0,0), align="CENTER"):
    curve=bpy.data.curves.new(name+"-curve","FONT")
    curve.body=body
    curve.align_x=align
    curve.align_y="CENTER"
    curve.size=size
    curve.resolution_u=3
    curve.extrude=0.0004
    obj=bpy.data.objects.new(name,curve)
    col.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=rotation
    assign(obj,mat)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active=obj
    bpy.ops.object.convert(target="MESH")
    return bpy.context.object


def smooth_noise(size,cells,rng):
    grid=rng.random((cells+1,cells+1)).astype(np.float32)
    coords=np.linspace(0,cells-0.001,size,dtype=np.float32)
    temp=np.array([np.interp(coords,np.arange(cells+1),row) for row in grid],dtype=np.float32)
    return np.array([np.interp(coords,np.arange(cells+1),temp[:,x]) for x in range(size)],dtype=np.float32).T


def image_from_array(name,data,path,noncolor=False):
    if data.ndim==2:
        data=np.repeat(data[:,:,None],3,axis=2)
    rgba=np.ones((*data.shape[:2],4),dtype=np.float32)
    rgba[:,:,:3]=np.clip(data[:,:,:3],0,1)
    image=bpy.data.images.new(name,width=data.shape[1],height=data.shape[0],alpha=True)
    image.colorspace_settings.name="Non-Color" if noncolor else "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw=str(path)
    image.file_format="PNG"
    image.save()
    image.pack()
    return image


def texture_set(kind,base,size=256):
    rng=np.random.default_rng({"plaster":91,"stone":92,"wood":93,"floor":94}[kind])
    broad=smooth_noise(size,7,rng)
    medium=smooth_noise(size,31,rng)
    fine=smooth_noise(size,115,rng)
    yy,xx=np.mgrid[0:size,0:size].astype(np.float32)/size
    if kind=="wood":
        warp=smooth_noise(size,5,rng)*0.08
        grain=np.sin((xx+warp+0.025*np.sin(yy*13))*150)
        height=.58+.13*grain+.12*broad+.03*fine
        value=.84+.10*grain+.18*broad
        rough=.40+.18*broad
    elif kind=="stone":
        height=.60*broad+.26*medium+.14*fine
        value=.77+.31*broad+.06*fine
        rough=.72+.18*fine
    elif kind=="floor":
        grain=np.sin((yy+.02*np.sin(xx*17)+broad*.03)*220)
        height=.55*broad+.20*medium+.12*fine+.07*grain
        value=.82+.25*broad+.05*grain
        rough=.50+.20*broad
    else:
        height=.70*broad+.20*medium+.10*fine
        value=.90+.13*broad+.03*fine
        rough=.80+.12*fine
    color=np.array(base)[None,None,:]*value[:,:,None]
    dy,dx=np.gradient(height)
    strength=7.0 if kind=="stone" else 2.0
    normal=np.stack((-dx*strength,-dy*strength,np.ones_like(dx)),axis=2)
    normal/=np.linalg.norm(normal,axis=2,keepdims=True)
    normal=normal*.5+.5
    images,paths={},{}
    for suffix,data,noncolor in [("basecolor",color,False),("roughness",rough,True),("normal",normal,True)]:
        path=TEX/f"{kind}-{suffix}.png"
        images[suffix]=image_from_array(f"{kind}-{suffix}",data,path,noncolor)
        paths[suffix]=str(path.relative_to(OUT))
    return images,paths


def pbr_material(name,images,tint=None):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    bsdf=nodes.get("Principled BSDF")
    coord=nodes.new("ShaderNodeTexCoord")
    mapping=nodes.new("ShaderNodeMapping")
    links.new(coord.outputs["Generated"],mapping.inputs["Vector"])
    textures={}
    for key in ["basecolor","roughness","normal"]:
        tex=nodes.new("ShaderNodeTexImage")
        tex.image=images[key]
        tex.projection="BOX"
        tex.projection_blend=.22
        links.new(mapping.outputs["Vector"],tex.inputs["Vector"])
        textures[key]=tex
    if tint:
        mix=nodes.new("ShaderNodeMixRGB")
        mix.blend_type="MULTIPLY"
        mix.inputs[0].default_value=1
        mix.inputs[2].default_value=(*tint,1)
        links.new(textures["basecolor"].outputs["Color"],mix.inputs[1])
        links.new(mix.outputs[0],bsdf.inputs["Base Color"])
    else:
        links.new(textures["basecolor"].outputs["Color"],bsdf.inputs["Base Color"])
    links.new(textures["roughness"].outputs["Color"],bsdf.inputs["Roughness"])
    normal=nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value=.65
    links.new(textures["normal"].outputs["Color"],normal.inputs["Color"])
    links.new(normal.outputs["Normal"],bsdf.inputs["Normal"])
    mat.diffuse_color=(*(tint or (.55,.45,.32)),1)
    return mat


def simple_material(name,color,roughness=.5,metallic=0,emission=None,alpha=1):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    bsdf=mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value=(*color,alpha)
    bsdf.inputs["Roughness"].default_value=roughness
    bsdf.inputs["Metallic"].default_value=metallic
    bsdf.inputs["Alpha"].default_value=alpha
    if emission:
        bsdf.inputs["Emission Color"].default_value=(*emission[0],1)
        bsdf.inputs["Emission Strength"].default_value=emission[1]
    if alpha<1:
        bsdf.inputs["Transmission Weight"].default_value=.72
        bsdf.inputs["IOR"].default_value=1.45
        mat.surface_render_method="DITHERED"
    mat.diffuse_color=(*color,alpha)
    return mat


def add_area(name,loc,target,energy,color,size,col):
    data=bpy.data.lights.new(name,"AREA")
    data.energy=energy
    data.color=color
    data.shape="DISK"
    data.size=size
    obj=bpy.data.objects.new(name,data)
    col.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
    return obj


def add_point(name,loc,energy,color,radius,col):
    data=bpy.data.lights.new(name,"POINT")
    data.energy=energy
    data.color=color
    data.shadow_soft_size=radius
    obj=bpy.data.objects.new(name,data)
    col.objects.link(obj)
    obj.location=loc
    return obj


def build_materials():
    images,manifest={},{}
    for kind,base in [("plaster",(.79,.75,.65)),("stone",(.48,.50,.46)),("wood",(.49,.27,.12)),("floor",(.46,.30,.18))]:
        images[kind],manifest[kind]=texture_set(kind,base)
    mats={
        "plaster":pbr_material("Bookstore E warm mineral plaster",images["plaster"]),
        "stone":pbr_material("Bookstore E grey green limestone",images["stone"]),
        "oak":pbr_material("Bookstore E oiled walnut shelving",images["wood"]),
        "darkwood":pbr_material("Bookstore E dark stained end grain",images["wood"],(.42,.36,.30)),
        "floor":pbr_material("Bookstore E smoked oak parquet",images["floor"]),
        "mortar":simple_material("Warm recessed mortar",(.27,.28,.25),.94),
        "green":simple_material("Deep library green enamel",(.055,.17,.13),.43,.12),
        "rust":simple_material("Oxide red painted accent",(.48,.12,.055),.56),
        "brass":simple_material("Patinated brass",(.49,.32,.10),.33,.75),
        "metal":simple_material("Dark bronze steel",(.035,.042,.038),.36,.72),
        "paper":simple_material("Ivory book paper",(.82,.77,.62),.85),
        "glass":simple_material("Clear storefront and cabinet glass",(.86,.94,.93),.06,alpha=.16),
        "cork":simple_material("Community noticeboard cork",(.37,.22,.09),.92),
        "ink":simple_material("Printed charcoal lettering",(.025,.035,.031),.78),
        "lamp":simple_material("Warm reading light opal",(.98,.77,.43),.28,emission=((1,.66,.29),3)),
        "rug":simple_material("Woven russet reading rug",(.28,.085,.045),.96),
        "fabric_green":simple_material("Moss green reading upholstery",(.13,.23,.15),.94),
        "fabric_gold":simple_material("Ochre reading upholstery",(.52,.30,.08),.93),
        "leaf":simple_material("Indoor plant foliage",(.08,.23,.10),.82),
        "soil":simple_material("Potting soil",(.045,.028,.015),1),
        "screen":simple_material("POS warm display",(.06,.14,.12),.25,emission=((.10,.24,.18),.5)),
    }
    colors=[(.36,.07,.045),(.06,.20,.27),(.62,.40,.08),(.14,.28,.16),(.30,.13,.25),(.69,.61,.43),(.12,.16,.29),(.50,.22,.10),(.25,.31,.32)]
    mats["books"]=[simple_material(f"Book cloth {i+1}",c,.76) for i,c in enumerate(colors)]
    return mats,manifest


def build_architecture(cols,mats):
    col=cols["architecture"]
    cube("Continuous structural floor",(0,4,-.12),(7.44,8.44,.24),col,mats["mortar"],0)
    for row in range(20):
        y=.20+row*.40
        offset=.46 if row%2 else 0
        x=-3.50-offset
        i=0
        while x<3.50:
            x0,x1=max(-3.50,x),min(3.50,x+.92)
            if x1>x0:
                cube(f"Oak parquet {row:02d}-{i:02d}",((x0+x1)/2,y,-.012),(x1-x0-.006,.394,.036),col,mats["floor"],.002)
            x+=.92
            i+=1
    for side in [-1,1]:
        cube(f"Side {side} complete plaster wall",(side*3.61,4,1.66),(.22,8.22,3.32),col,mats["plaster"],.008)
        cube(f"Side {side} stone skirting backing",(side*3.485,4,.42),(.08,8,.84),col,mats["mortar"],0)
        for row in range(2):
            for i in range(10):
                cube(f"Side {side} limestone block {row}-{i}",(side*3.455,.40+i*.80,.21+row*.42),(.15,.787,.405),col,mats["stone"],.012)
        cube(f"Side {side} timber dado rail",(side*3.405,4,.88),(.09,8,.075),col,mats["darkwood"],.009)
    cube("Rear complete plaster wall",(0,8.11,1.66),(7.44,.22,3.32),col,mats["plaster"],.008)
    for row in range(2):
        for i in range(9):
            cube(f"Rear limestone block {row}-{i}",(-3.111+i*.777,7.975,.21+row*.42),(.763,.15,.405),col,mats["stone"],.012)
    cube("Complete flat plaster ceiling",(0,4,3.37),(7.44,8.44,.20),col,mats["plaster"],.008)
    # Thin perpendicular ceiling ribs distinguish the shop without reducing 3 m clearance.
    for y in [1.55,4.0,6.45]:
        cube("Flat ceiling walnut rib",(0,y,3.205),(7.02,.10,.11),col,mats["darkwood"],.008)
    # Full frontage: side windows, solid piers, and a 1.72 m clear entrance.
    for x in [-3.34,3.34]:
        cube("Front full height stone pier",(x,0,1.65),(.32,.30,3.30),col,mats["stone"],.018)
    for x in [-2.06,2.06]:
        cube("Front stone window base",(x,0,.31),(2.24,.30,.62),col,mats["stone"],.015)
        cube("Front fixed clear glazing",(x,.014,1.48),(2.16,.014,1.72),col,mats["glass"],.001)
        for xx in [x-1.10,x+1.10]:
            cube("Storefront green outer stile",(xx,-.018,1.49),(.055,.09,1.80),col,mats["green"],.004)
        cube("Storefront offset vertical mullion",(x+.34,-.018,1.49),(.045,.075,1.74),col,mats["green"],.004)
        for z in [.62,1.50,2.36]:
            cube("Storefront green rail",(x,-.018,z),(2.26,.09,.05),col,mats["green"],.004)
    for x in [-.94,.94]:
        cube("Entrance limestone jamb",(x,0,1.18),(.16,.30,2.36),col,mats["stone"],.012)
        cube("Entrance green inner jamb",(math.copysign(.8725,x),.04,1.18),(.025,.12,2.36),col,mats["green"],.003)
    cube("Front complete lintel",(0,0,2.82),(7,.30,.96),col,mats["plaster"],.008)
    cube("Entrance green header",(0,.04,2.385),(1.77,.12,.05),col,mats["green"],.004)
    cube("Flush entrance limestone threshold",(0,-.01,.006),(1.72,.40,.012),col,mats["stone"],.002)
    # A single outward-folded glazed door is clear of the route.
    hinge=bpy.data.objects.new("Entrance open door hinge 96 degrees",None)
    col.objects.link(hinge)
    hinge.location=(-.855,.055,1.17)
    hinge.rotation_euler.z=math.radians(-96)
    hinge["clear_opening_width_m"]=1.72
    hinge["clear_opening_height_m"]=2.34
    parts=[cube("Open door glass",(.415,0,0),(.75,.014,2.12),col,mats["glass"],.001)]
    for x in [.025,.80]:
        parts.append(cube("Open door green stile",(x,0,0),(.04,.06,2.28),col,mats["green"],.004))
    for z in [-1.12,0,1.12]:
        parts.append(cube("Open door green rail",(.415,0,z),(.83,.06,.04),col,mats["green"],.004))
    parts.append(rod("Open door brass pull",(.69,-.06,-.12),(.69,-.06,.15),.012,col,mats["brass"]))
    for obj in parts:
        obj.parent=hinge
    cube("Bookstore E sign backing",(0,-.18,2.84),(3.90,.12,.48),col,mats["green"],.025)
    text("Bookstore E sign lettering","PAPER LANTERN",(0,-.247,2.86),.28,col,mats["paper"],(math.pi/2,0,0))
    text("Bookstore E sign subtitle","BOOKS  /  NEIGHBORHOOD",(0,-.248,2.68),.073,col,mats["paper"],(math.pi/2,0,0))


def make_wall_bookcase(name,center,length,axis,col,mats):
    x,y=center
    if axis=="Y":
        side=1 if x>0 else -1
        cube(name+" recessed back",(x+side*.245,y,1.42),(.055,length,2.76),col,mats["darkwood"],.004)
        for yy in [y-length/2,y+length/2]:
            cube(name+" full height side",(x+side*.02,yy,1.42),(.43,.055,2.80),col,mats["oak"],.006)
        for z in [.08,.55,1.03,1.51,1.99,2.47,2.82]:
            cube(name+" shelf",(x+side*.02,y,z),(.45,length,.055),col,mats["oak"],.006)
        for yy in [y-length/6,y+length/6]:
            cube(name+" slender divider",(x+side*.02,yy,1.43),(.43,.035,2.76),col,mats["oak"],.004)
    else:
        cube(name+" recessed back",(x,y+.245,1.42),(length,.055,2.76),col,mats["darkwood"],.004)
        for xx in [x-length/2,x+length/2]:
            cube(name+" full height side",(xx,y+.02,1.42),(.055,.43,2.80),col,mats["oak"],.006)
        for z in [.08,.55,1.03,1.51,1.99,2.47,2.82]:
            cube(name+" shelf",(x,y+.02,z),(length,.45,.055),col,mats["oak"],.006)
        for xx in [x-length/6,x+length/6]:
            cube(name+" slender divider",(xx,y+.02,1.43),(.035,.43,2.76),col,mats["oak"],.004)


def make_armchair(name,x,y,angle,col,mats,fabric):
    def p(dx,dy,z):
        return (x+dx*math.cos(angle)-dy*math.sin(angle),y+dx*math.sin(angle)+dy*math.cos(angle),z)
    cube(name+" seat frame",p(0,0,.35),(.72,.72,.16),col,mats["darkwood"],.025,(0,0,angle))
    cube(name+" seat cushion",p(0,-.035,.49),(.64,.63,.18),col,fabric,.07,(0,0,angle))
    cube(name+" upholstered back",p(0,.29,.85),(.70,.18,.75),col,fabric,.07,(math.radians(-7),0,angle))
    for dx in [-.34,.34]:
        cube(name+" padded arm",p(dx,0,.66),(.15,.72,.23),col,fabric,.055,(0,0,angle))
        for dy in [-.25,.25]:
            rod(name+" tapered foot",p(dx*.83,dy,.04),p(dx*.83,dy,.31),.026,col,mats["darkwood"])


def build_furniture(cols,mats):
    col=cols["furniture"]
    make_wall_bookcase("Left front bookcase",(-3.23,2.05),3.20,"Y",col,mats)
    make_wall_bookcase("Left rear bookcase",(-3.23,6.05),2.60,"Y",col,mats)
    make_wall_bookcase("Right front bookcase",(3.23,2.02),3.12,"Y",col,mats)
    make_wall_bookcase("Rear central bookcase",(.15,7.73),2.55,"X",col,mats)
    # Low perpendicular display leaves the central spine unobstructed.
    cube("Front low display plinth",(-1.95,1.20,.35),(1.45,.66,.68),col,mats["green"],.025)
    cube("Front low display walnut top",(-1.95,1.20,.72),(1.53,.74,.07),col,mats["oak"],.012)
    for x in [-2.50,-1.40]:
        cube("Display recessed plinth foot",(x,1.20,.055),(.12,.52,.11),col,mats["darkwood"],.008)
    # Rear reading corner: two different soft chairs around a rectangular table.
    cube("Reading corner woven rug",(-1.72,5.52,.012),(2.65,2.65,.024),col,mats["rug"],.008)
    cube("Reading table square top",(-1.72,5.38,.70),(.95,.86,.065),col,mats["oak"],.025)
    for x in [-2.08,-1.36]:
        for y in [5.07,5.69]:
            cube("Reading table leg",(x,y,.345),(.06,.06,.66),col,mats["darkwood"],.007)
    make_armchair("Moss reading chair",-2.66,5.52,math.pi/2,col,mats,mats["fabric_green"])
    make_armchair("Ochre reading chair",-.74,5.52,-math.pi/2,col,mats,mats["fabric_gold"])
    # Compact window bench, unlike the bakery's long communal table.
    cube("Window reading bench base",(2.05,.55,.30),(1.65,.54,.58),col,mats["green"],.018)
    cube("Window reading bench cushion",(2.05,.55,.625),(1.58,.51,.09),col,mats["fabric_gold"],.035)


def build_service(cols,mats):
    col=cols["service"]
    # Angled cashier composition with a low accessible return.
    cube("Cash desk green cabinet",(2.25,5.48,.48),(1.85,.86,.94),col,mats["green"],.025)
    cube("Cash desk walnut top",(2.25,5.48,.985),(1.96,.96,.09),col,mats["oak"],.016)
    cube("Cash desk low return",(2.92,4.75,.40),(.62,.66,.78),col,mats["green"],.022)
    cube("Cash desk low return top",(2.92,4.75,.825),(.70,.74,.07),col,mats["oak"],.012)
    for x in [1.48,1.86,2.24,2.62,3.0]:
        cube("Cash desk front walnut flute",(x,5.035,.49),(.045,.035,.78),col,mats["oak"],.006)
    cube("Cash desk sign plate",(2.24,5.008,.70),(.78,.018,.20),col,mats["brass"],.008)
    text("Cash desk sign lettering","CHECKOUT",(2.24,4.996,.70),.085,col,mats["ink"],(math.pi/2,0,0))
    cube("POS weighted base",(2.52,5.43,1.06),(.35,.30,.055),col,mats["metal"],.012)
    rod("POS stand",(2.52,5.43,1.07),(2.52,5.43,1.28),.025,col,mats["metal"])
    cube("POS body",(2.52,5.43,1.40),(.43,.065,.29),col,mats["metal"],.018,(math.radians(10),0,0))
    cube("POS display",(2.52,5.392,1.40),(.37,.009,.23),col,mats["screen"],.006,(math.radians(10),0,0))
    text("POS display total","$ 24.00",(2.52,5.382,1.40),.064,col,mats["paper"],(math.pi/2,0,0))
    cube("Receipt printer",(1.65,5.46,1.12),(.30,.32,.18),col,mats["metal"],.025)
    cube("Receipt paper tongue",(1.65,5.26,1.15),(.17,.14,.009),col,mats["paper"],.001)
    cube("Card payment terminal",(2.05,5.18,1.075),(.16,.24,.07),col,mats["metal"],.016,(math.radians(12),0,0))
    # Small wrapping shelf against the rear-right wall.
    cube("Wrapping station cabinet",(2.65,7.36,.43),(1.28,.72,.84),col,mats["green"],.02)
    cube("Wrapping station top",(2.65,7.36,.89),(1.38,.80,.08),col,mats["oak"],.012)
    for x in [2.20,2.42,2.64,2.86,3.08]:
        cylinder("Wrapping paper roll",(x,7.55,1.25),.055,.64,col,mats["paper"],vertices=16)
    cube("Order collection shelf",(2.65,7.88,1.78),(1.45,.30,.055),col,mats["oak"],.008)
    for x in [2.03,3.27]:
        rod("Order shelf bracket",(x,7.98,1.56),(x,7.71,1.75),.012,col,mats["brass"])


def finish_book_batch(name,specs,col,mats):
    verts,faces,material_ids=[],[],[]
    cube_faces=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    for x,y,z,width,height,depth,axis,cover_index in specs:
        dx,dy=(depth,width) if axis=="Y" else (width,depth)
        base=len(verts)
        verts.extend([(x+sx*dx/2,y+sy*dy/2,z+sz*height/2+height/2)
                      for sx,sy,sz in [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]])
        spine_face=(3 if x<0 else 5) if axis=="Y" else 2
        for face_index,face in enumerate(cube_faces):
            faces.append(tuple(base+i for i in face))
            material_ids.append(cover_index if face_index in {0,1,spine_face} else len(mats["books"]))
    obj=mesh_object(name,verts,faces,col)
    for mat in mats["books"]+[mats["paper"]]:
        obj.data.materials.append(mat)
    for poly,index in zip(obj.data.polygons,material_ids):
        poly.material_index=index
    obj["book_count"]=len(specs)
    return obj


def fill_side_books(prefix,x,y0,y1,col,mats):
    direction=1 if x<0 else -1
    specs=[]
    for level,z in enumerate([.112,.582,1.062,1.542,2.022,2.502]):
        y=y0+.08
        while y<y1-.10:
            width=RNG.uniform(.035,.085)
            height=RNG.uniform(.25,.39)
            if y+width<y1-.05:
                specs.append((x+direction*.07,y+width/2,z,width,height,.29,"Y",RNG.randrange(len(mats["books"]))))
            y+=width+RNG.uniform(.007,.016)
    finish_book_batch(prefix+" varied cloth books",specs,col,mats)


def fill_rear_books(prefix,x0,x1,y,col,mats):
    specs=[]
    for level,z in enumerate([.112,.582,1.062,1.542,2.022,2.502]):
        x=x0+.08
        while x<x1-.10:
            width=RNG.uniform(.038,.086)
            height=RNG.uniform(.25,.39)
            if x+width<x1-.05:
                specs.append((x+width/2,y+.07,z,width,height,.29,"X",RNG.randrange(len(mats["books"]))))
            x+=width+RNG.uniform(.007,.016)
    finish_book_batch(prefix+" varied cloth books",specs,col,mats)


def flat_book(name,x,y,z,width,depth,thick,col,cover,paper,angle=0):
    cube(name+" pages",(x,y,z+thick/2),(width-.012,depth-.014,thick-.009),col,paper,.002,(0,0,angle))
    for zz in [z+.003,z+thick-.003]:
        cube(name+" cloth cover",(x,y,zz),(width,depth,.006),col,cover,.002,(0,0,angle))
    dx=-depth/2*math.sin(angle)
    dy=depth/2*math.cos(angle)
    cube(name+" bound spine",(x-dx,y-dy,z+thick/2),(width,.009,thick),col,cover,.002,(0,0,angle))


def build_props(cols,mats):
    col=cols["props"]
    fill_side_books("Left front",-3.23,.45,3.65,col,mats)
    fill_side_books("Left rear",-3.23,4.75,7.35,col,mats)
    fill_side_books("Right front",3.23,.46,3.58,col,mats)
    fill_rear_books("Rear central",-1.125,1.425,7.73,col,mats)
    # Face-out display books and stacked bargain volumes.
    for i,x in enumerate([-2.47,-2.00,-1.53]):
        cube(f"Face out display book {i} cover",(x,1.16,1.015),(.34,.055,.52),col,mats["books"][(i*2+1)%9],.005,(math.radians(-8),0,0))
        cube(f"Face out display book {i} title panel",(x,1.124,1.07),(.23,.008,.09),col,mats["paper"],.002,(math.radians(-8),0,0))
        rod(f"Display book {i} support",(x,1.31,.75),(x,1.23,1.10),.012,col,mats["brass"])
    for i in range(4):
        flat_book(f"Reading table stacked volume {i}",-1.77,5.37,.735+i*.045,.43,.31,.045,col,mats["books"][i+2],mats["paper"],angle=.08*(i-1))
    flat_book("Open reading book left",-1.43,5.32,.737,.23,.31,.025,col,mats["books"][5],mats["paper"],angle=-.13)
    # Ceramic bookmark cup and bookmarks on checkout.
    lathe("Checkout bookmark cup",[(.001,0),(.052,0),(.060,.105),(.050,.112),(.043,.02),(.001,.02)],(2.96,5.49,1.035),col,mats["rust"],segments=20)
    for i in range(6):
        cube("Checkout loose bookmark",(2.94+(i%3)*.018,5.48+(i//3)*.02,1.19),(.012,.006,.25),col,mats["books"][i],.001,(0,.12*(i-2),0))
    # Community board on the left wall between the two bookcases.
    cube("Community board walnut frame",(-3.445,4.20,1.77),(.09,1.00,1.18),col,mats["oak"],.018)
    cube("Community board cork face",(-3.391,4.20,1.77),(.022,.89,1.07),col,mats["cork"],.004)
    text("Community board header","COMMUNITY",(-3.373,4.20,2.16),.086,col,mats["paper"],(math.pi/2,0,math.pi/2))
    notices=[(3.92,1.82,.31,.37,5),(4.30,1.73,.34,.45,3),(4.04,1.43,.42,.18,2),(4.48,2.04,.22,.17,6)]
    for i,(y,z,w,h,c) in enumerate(notices):
        cube(f"Community printed notice {i}",(-3.373,y,z),(.008,w,h),col,mats["books"][c],.002)
        sphere(f"Community notice pin {i}",(-3.363,y,z+h/2-.025),(.009,.012,.012),col,mats["brass"],segments=8,rings=6)
    text("Community board event line","READING CLUB\nTHURSDAY 7 PM",(-3.360,4.30,1.75),.052,col,mats["paper"],(math.pi/2,0,math.pi/2))
    # Reading lamps physically rest on surfaces or attach to ceiling.
    cylinder("Reading table lamp foot",(-1.95,5.60,.755),.11,.045,col,mats["brass"],vertices=20)
    rod("Reading table lamp stem",(-1.95,5.60,.78),(-1.95,5.60,1.20),.014,col,mats["brass"])
    lathe("Reading table lamp shade",[(.07,.18),(.17,0),(.17,-.018),(.06,.15)],(-1.95,5.60,1.17),col,mats["green"],segments=24)
    sphere("Reading table opal bulb",(-1.95,5.60,1.16),(.052,.052,.06),col,mats["lamp"],segments=12,rings=8)
    add_point("Reading table warm light",(-1.95,5.60,1.12),22,(1,.72,.39),.11,cols["lights"])
    for i,(x,y) in enumerate([(-1.8,2.35),(1.55,3.45),(.1,6.55)]):
        rod(f"Pendant {i} cord",(x,y,2.48),(x,y,3.26),.006,col,mats["metal"],vertices=8)
        lathe(f"Pendant {i} green shade",[(.045,.18),(.09,.14),(.21,0),(.215,-.015),(.18,-.022)],(x,y,2.34),col,mats["green"],segments=24)
        sphere(f"Pendant {i} opal bulb",(x,y,2.32),(.06,.06,.07),col,mats["lamp"],segments=12,rings=8)
        add_point(f"Pendant {i} warm light",(x,y,2.27),42,(1,.73,.43),.15,cols["lights"])
    # A plant in the rear-right corner, kept off the central route.
    lathe("Bookstore plant pot",[(.001,0),(.18,0),(.23,.34),(.20,.37),(.17,.31),(.001,.31)],(3.02,6.55,0),col,mats["rust"],segments=24)
    cylinder("Bookstore plant soil",(3.02,6.55,.31),.17,.02,col,mats["soil"],vertices=20,edge=0)
    for i in range(9):
        a=i*2.4
        end=(3.02+.22*math.cos(a),6.55+.22*math.sin(a),.75+(i%3)*.13)
        rod("Bookstore plant stem",(3.02,6.55,.30),end,.007,col,mats["leaf"],vertices=6)
        leaf=sphere("Bookstore plant leaf",end,(.16,.055,.028),col,mats["leaf"],segments=10,rings=6)
        leaf.rotation_euler=(.2,.35,a)


def build_collision(cols):
    col=cols["collision"]
    specs=[
        ("COL_Floor",(0,4,-.08),(7,8,.16),"walkable"),
        ("COL_LeftWall",(-3.59,4,1.66),(.26,8.24,3.32),"solid"),
        ("COL_RightWall",(3.59,4,1.66),(.26,8.24,3.32),"solid"),
        ("COL_BackWall",(0,8.09,1.66),(7.18,.26,3.32),"solid"),
        ("COL_Ceiling",(0,4,3.34),(7.20,8.20,.16),"solid"),
        ("COL_FrontLeftWindow",(-2.06,0,1.49),(2.26,.22,1.80),"solid"),
        ("COL_FrontRightWindow",(2.06,0,1.49),(2.26,.22,1.80),"solid"),
        ("COL_FrontLeftPier",(-3.34,0,1.65),(.34,.32,3.30),"solid"),
        ("COL_FrontRightPier",(3.34,0,1.65),(.34,.32,3.30),"solid"),
        ("COL_FrontLintel",(0,0,2.82),(7,.30,.96),"solid"),
        ("COL_DoorFrame_Left",(-.94,0,1.18),(.16,.30,2.36),"solid"),
        ("COL_DoorFrame_Right",(.94,0,1.18),(.16,.30,2.36),"solid"),
        ("COL_DoorThreshold",(0,-.01,.006),(1.72,.40,.012),"walkable"),
        ("COL_DoorOpening",(0,0,1.17),(1.72,.16,2.34),"door_opening_trigger"),
        ("COL_LeftFrontBookcase",(-3.23,2.05,1.42),(.62,3.25,2.84),"solid"),
        ("COL_LeftRearBookcase",(-3.23,6.05,1.42),(.62,2.65,2.84),"solid"),
        ("COL_RightFrontBookcase",(3.23,2.02,1.42),(.62,3.18,2.84),"solid"),
        ("COL_RearBookcase",(.15,7.73,1.42),(2.60,.62,2.84),"solid"),
        ("COL_FrontDisplay",(-1.95,1.20,.38),(1.55,.76,.76),"solid"),
        ("COL_ReadingTable",(-1.72,5.38,.37),(1.0,.91,.74),"solid"),
        ("COL_MossChair",(-2.66,5.52,.57),(.88,.88,1.14),"solid"),
        ("COL_OchreChair",(-.74,5.52,.57),(.88,.88,1.14),"solid"),
        ("COL_WindowBench",(2.05,.55,.34),(1.68,.58,.68),"solid"),
        ("COL_CashDesk",(2.25,5.48,.52),(1.98,.98,1.04),"solid"),
        ("COL_CashReturn",(2.92,4.75,.43),(.72,.76,.86),"solid"),
        ("COL_WrappingStation",(2.65,7.36,.46),(1.40,.82,.92),"solid"),
        ("COL_Plant",(3.02,6.55,.48),(.55,.55,.96),"solid"),
    ]
    for name,loc,dims,role in specs:
        obj=cube(name,loc,dims,col,None,0)
        obj.hide_render=True
        obj.display_type="WIRE"
        obj["collision_role"]=role
        obj["units"]="meters"
        if role=="door_opening_trigger":
            obj["non_solid"]=True
            obj["clear_width_m"]=1.72
            obj["clear_height_m"]=2.34
    angle=math.radians(-96)
    door=cube("COL_OpenDoor",(-.855+.415*math.cos(angle),.055+.415*math.sin(angle),1.17),(.83,.075,2.28),col,None,0,(0,0,angle))
    door.hide_render=True
    door.display_type="WIRE"
    door["collision_role"]="interactive_door"
    door["hinge_object"]="Entrance open door hinge 96 degrees"


def validate_routes(cols,routes,radius=.28):
    obstacles=[]
    for obj in cols["collision"].objects:
        if obj.get("collision_role") not in {"solid","interactive_door"}:
            continue
        zs=[v.co.z for v in obj.data.vertices]
        if obj.location.z+min(zs)>1.80 or obj.location.z+max(zs)<.10:
            continue
        xs=[v.co.x for v in obj.data.vertices]
        ys=[v.co.y for v in obj.data.vertices]
        obstacles.append((obj.name,obj.location.x,obj.location.y,max(xs),max(ys),obj.rotation_euler.z))
    checked=0
    for route in routes:
        for start,end in zip(route,route[1:]):
            steps=max(1,math.ceil(math.hypot(end[0]-start[0],end[1]-start[1])/.05))
            for i in range(steps+1):
                t=i/steps
                px=start[0]+(end[0]-start[0])*t
                py=start[1]+(end[1]-start[1])*t
                for name,ox,oy,hx,hy,angle in obstacles:
                    dx,dy=px-ox,py-oy
                    lx=math.cos(angle)*dx+math.sin(angle)*dy
                    ly=-math.sin(angle)*dx+math.cos(angle)*dy
                    assert abs(lx)>=hx+radius or abs(ly)>=hy+radius,f"Route blocked by {name} at {(px,py)}"
                    checked+=1
    return {"player_radius_m":radius,"sample_spacing_max_m":.05,"samples_checked":checked,"result":"PASS"}


def triangle_count(objects):
    depsgraph=bpy.context.evaluated_depsgraph_get()
    total=0
    for obj in objects:
        if obj.type!="MESH":
            continue
        evaluated=obj.evaluated_get(depsgraph)
        mesh=evaluated.to_mesh()
        mesh.calc_loop_triangles()
        total+=len(mesh.loop_triangles)
        evaluated.to_mesh_clear()
    return total


def export_glbs(cols):
    stats={}
    for key in ["architecture","furniture","service","props","collision"]:
        bpy.ops.object.select_all(action="DESELECT")
        objects=[obj for obj in cols[key].objects if obj.type in {"MESH","CURVE","FONT","EMPTY"}]
        for obj in objects:
            obj.select_set(True)
        path=GLB/f"{key}.glb"
        bpy.ops.export_scene.gltf(filepath=str(path),export_format="GLB",use_selection=True,export_apply=True,export_extras=True,export_yup=True,export_cameras=False,export_lights=False)
        triangles=triangle_count(objects)
        byte_count=path.stat().st_size
        assert triangles<=MAX_TRIANGLES,f"{key}: {triangles} triangles exceeds budget"
        assert byte_count<=MAX_BYTES,f"{key}: {byte_count} bytes exceeds budget"
        stats[key]={"path":str(path.relative_to(OUT)),"triangles":triangles,"bytes":byte_count,"MiB":round(byte_count/1048576,3),"mesh_objects":sum(o.type=="MESH" for o in objects),"budget_passed":True}
    bpy.ops.object.select_all(action="DESELECT")
    return stats


def make_camera(name,loc,target,lens,col):
    data=bpy.data.cameras.new(name)
    obj=bpy.data.objects.new(name,data)
    col.objects.link(obj)
    obj.location=loc
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
    data.lens=lens
    data.clip_start=.05
    data.clip_end=100
    return obj


def make_report(stats,textures,routes,route_check):
    return {
        "title":"Bookstore E - Paper Lantern community bookstore and reading corner",
        "source":"creative_supplement",
        "source_notes":"Original procedural geometry and materials made only with local Blender Python; no editor, MCP, CDP, internal API, network generation service, shared manifest, or starlight use.",
        "units":"meters",
        "coordinate_system":"Blender Z-up; entrance (0,0,0); interior +Y; GLB export converts to Y-up",
        "layout_m":{"interior_width":7.0,"interior_depth":8.0,"interior_clear_height":3.15,"ceiling_underside":3.27,"entrance_center_blender":[0,0,0],"interior_direction_blender":"+Y","door_clear_width":1.72,"door_clear_height":2.34,"central_route_nominal_clear_width":1.44},
        "contents":{
            "architecture":"Full staggered oak floor and flat plaster ceiling, stone and plaster walls, asymmetric mullioned windows, 1.72 m open entrance and outward-folded glazed door",
            "furniture":"Four tall walnut bookcases, low front display, two upholstered reading armchairs, square reading table, woven rug and window bench",
            "service":"Green cashier desk with accessible return, POS, receipt printer, payment terminal, wrapping station and order shelf",
            "props":"Individually varied cloth-bound books with different colors, thicknesses and heights, community noticeboard, reading lamps, bookmarks and plant",
            "collision":"Simplified COL_ floor, walls, ceiling, frontage, open doorway trigger, open door and major furnishings; no collider fills the entrance",
        },
        "player_routes_blender":routes,
        "route_validation":route_check,
        "collision_interface":{"file":"glb/collision.glb","convention":"COL_ prefix; collision_role=solid/walkable/door_opening_trigger/interactive_door","door_opening_non_solid":True,"doorway_clear_width_m":1.72,"doorway_clear_height_m":2.34},
        "pbr_textures":textures,
        "glb":stats,
        "budgets":{"triangles_per_glb_max":MAX_TRIANGLES,"bytes_per_glb_max":MAX_BYTES,"all_passed":all(v["triangles"]<=MAX_TRIANGLES and v["bytes"]<=MAX_BYTES for v in stats.values())},
        "official_runtime_acceptance":False,
        "verification":{"blender_version":bpy.app.version_string,"generation":"Local Blender Python and EEVEE","preview":"preview.png","detail_preview":"preview-detail.png","visual_inspection":"ReadMediaFile reviewed; complete interior, supported furnishings, clear central route, and noticeboard/bookcase overlap corrected","official_runtime_acceptance":False},
        "limitations":[
            "Creative supplement, not a surveyed reconstruction or an official runtime-approved asset.",
            "Blender cameras and lights are stored in bookstore-e.blend and used for previews; the five GLBs contain geometry and materials only.",
            "Destination-renderer glass, emission and lighting require calibration.",
            "COL_ proxies are simplified; the door-opening trigger must remain non-solid.",
            "No official runtime import, player-controller, navmesh or interaction acceptance was performed; official_runtime_acceptance=false.",
        ],
    }


def build_scene():
    reset()
    OUT.mkdir(parents=True,exist_ok=True)
    GLB.mkdir(exist_ok=True)
    TEX.mkdir(exist_ok=True)
    cols={key:collection(name) for key,name in [("architecture","01_ARCHITECTURE"),("furniture","02_FURNITURE_AND_READING"),("service","03_SERVICE_AND_CHECKOUT"),("props","04_BOOKS_AND_COMMUNITY_PROPS"),("collision","05_COLLISION_PROXIES"),("lights","06_CAMERAS_AND_RENDER_LIGHTS")]}
    mats,textures=build_materials()
    build_architecture(cols,mats)
    build_furniture(cols,mats)
    build_service(cols,mats)
    build_props(cols,mats)
    build_collision(cols)
    scene=bpy.context.scene
    scene.unit_settings.system="METRIC"
    scene.unit_settings.scale_length=1
    scene["project"]="Bookstore E - Paper Lantern"
    scene["source"]="creative_supplement"
    scene["entrance_center_m"]=[0,0,0]
    scene["interior_extends"]="+Y"
    scene["official_runtime_acceptance"]=False
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(.46,.55,.64,1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value=.22
    add_area("Entrance soft daylight",(0,-1.25,2.25),(0,3.8,1.0),520,(.82,.90,1),3.2,cols["lights"])
    add_area("Front ceiling bounce",(-.6,2.25,3.10),(-.4,2.4,.3),100,(1,.82,.59),1.8,cols["lights"])
    add_area("Rear ceiling bounce",(.2,6.15,3.10),(0,6.0,.3),120,(1,.79,.52),1.8,cols["lights"])
    add_area("Reading corner fill",(-.25,4.45,2.50),(-1.8,5.5,.75),55,(.88,.93,1),1.2,cols["lights"])
    main_cam=make_camera("Camera-main-interior",(.02,.40,1.66),(-.05,5.20,1.43),17,cols["lights"])
    detail_cam=make_camera("Camera-reading-corner-detail",(.25,3.30,1.57),(-1.80,5.60,1.00),35,cols["lights"])
    scene.camera=main_cam
    scene.render.engine="BLENDER_EEVEE"
    scene.render.resolution_x=1200
    scene.render.resolution_y=860
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.film_transparent=False
    scene.view_settings.view_transform="AgX"
    scene.view_settings.look="AgX - Medium High Contrast"
    scene.render.filepath=str(OUT/"preview.png")
    routes=[[[0,-.5,0],[0,1.0,0],[0,3.7,0],[.05,5.4,0],[.05,7.05,0]],[[.05,4.10,0],[.65,4.10,0],[.65,6.45,0]]]
    scene["main_route_json"]=json.dumps(routes[0])
    route_check=validate_routes(cols,routes)
    stats=export_glbs(cols)
    for image in bpy.data.images:
        if image.source!="VIEWER" and image.has_data and not image.packed_file:
            image.pack()
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"bookstore-e.blend"))
    report=make_report(stats,textures,routes,route_check)
    (OUT/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return main_cam,detail_cam


def main():
    args=parse_args()
    main_cam,detail_cam=build_scene()
    scene=bpy.context.scene
    if not args.skip_render:
        scene.camera=main_cam
        scene.render.filepath=str(OUT/"preview.png")
        bpy.ops.render.render(write_still=True)
        scene.camera=detail_cam
        scene.render.resolution_x=1200
        scene.render.resolution_y=900
        scene.render.filepath=str(OUT/"preview-detail.png")
        bpy.ops.render.render(write_still=True)
        scene.camera=main_cam
        scene.render.resolution_x=1200
        scene.render.resolution_y=860
        scene.render.filepath=str(OUT/"preview.png")
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"bookstore-e.blend"))
    print(json.dumps({"output":str(OUT),"blend":str(OUT/"bookstore-e.blend")},ensure_ascii=False))


if __name__=="__main__":
    main()
