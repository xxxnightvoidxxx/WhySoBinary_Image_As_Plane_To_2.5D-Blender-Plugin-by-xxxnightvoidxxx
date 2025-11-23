bl_info = {
    "name": "Image Plane Advanced Setup",
    "author": "Your Name",
    "version": (1, 4, 1),
    "blender": (4, 5, 0),
    "location": "View3D > Sidebar > Tools",
    "description": "Automatically setup image plane with modifiers and material nodes",
    "category": "Object",
}

import bpy
import os
from bpy.types import Operator, Panel, PropertyGroup
from bpy.props import StringProperty, IntProperty, FloatProperty
from bpy_extras.io_utils import ImportHelper


class ImagePlaneProperties(PropertyGroup):
    """Properties for the image plane setup"""
    
    subdivisions: IntProperty(
        name="Number of Cuts",
        description="Number of subdivisions for the plane",
        default=40,
        min=1,
        max=200
    )
    
    smooth_factor: FloatProperty(
        name="Smooth Factor",
        description="Corrective smooth factor",
        default=0.4,
        min=0.0,
        max=1.0
    )
    
    smooth_iterations: IntProperty(
        name="Iterations",
        description="Number of smooth iterations",
        default=200,
        min=1,
        max=1000
    )
    
    subdivision_levels: IntProperty(
        name="Subdivision Levels",
        description="Viewport subdivision levels",
        default=4,
        min=1,
        max=10
    )
    
    displacement_strength: FloatProperty(
        name="Displacement Strength",
        description="Strength of displacement modifier",
        default=0.4,
        min=0.0,
        max=2.0
    )
    
    displacement_midlevel: FloatProperty(
        name="Displacement Midlevel",
        description="Midlevel for displacement modifier",
        default=0.35,
        min=0.0,
        max=1.0
    )


class IMAGEPLANE_OT_setup(Operator, ImportHelper):
    """Setup image plane with all modifiers and materials"""
    bl_idname = "imageplane.setup"
    bl_label = "Select Image and Setup"
    bl_description = "Create image plane with advanced setup"
    bl_options = {'REGISTER', 'UNDO'}
    
    filename_ext = ".jpg;.png;.jpeg;.tiff;.bmp;.tga"
    
    filter_glob: StringProperty(
        default="*.jpg;*.png;*.jpeg;*.tiff;*.bmp;*.tga",
        options={'HIDDEN'},
        maxlen=255,
    )
    
    def execute(self, context):
        return setup_image_plane(context, self, self.filepath)


def setup_image_plane(context, operator, image_path):
    """Main function to setup the image plane"""
    scene = context.scene
    props = scene.image_plane_props
    
    if not image_path or not os.path.exists(image_path):
        operator.report({'ERROR'}, "Image file not found. Please select a valid image file.")
        return {'CANCELLED'}
    
    try:
        # Step 1: Delete everything from the screen (A+Del equivalent)
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False, confirm=False)
        
        # Step 2: Add Image as Plane
        bpy.ops.mesh.primitive_plane_add(size=2, enter_editmode=False, align='WORLD', location=(0, 0, 0), scale=(1, 1, 1))
        plane = bpy.context.active_object
        plane.name = "Image_Plane"
        
        # Step 3: Add UV map
        bpy.ops.object.editmode_toggle()
        bpy.ops.uv.unwrap(method='ANGLE_BASED', fill_holes=True, correct_aspect=True, use_subsurf_data=False, margin=0.001)
        bpy.ops.object.editmode_toggle()
        
        # Step 4: Subdivide number of cuts 40
        bpy.ops.object.editmode_toggle()
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.mesh.subdivide(number_cuts=props.subdivisions)
        bpy.ops.object.editmode_toggle()
        
        # Step 5: Add new material
        material = bpy.data.materials.new(name="ImageMaterial")
        material.use_nodes = True
        material.blend_method = 'BLEND'  # Enable transparency for alpha
        plane.data.materials.append(material)
        
        # Clear existing nodes
        nodes = material.node_tree.nodes
        nodes.clear()
        
        # Create nodes
        links = material.node_tree.links
        
        # Principled BSDF
        bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
        bsdf.location = (400, 0)
        
        # Output node
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (600, 0)
        
        # Image Texture node
        tex_image = nodes.new(type='ShaderNodeTexImage')
        tex_image.location = (-600, 200)
        
        # Load image
        image = bpy.data.images.load(image_path)
        tex_image.image = image
        
        # Color Ramp node
        color_ramp = nodes.new(type='ShaderNodeValToRGB')
        color_ramp.location = (-400, 200)
        
        # Invert node
        invert = nodes.new(type='ShaderNodeInvert')
        invert.location = (-200, 200)
        
        # Connect nodes as specified:
        # Image Texture -> Color Ramp -> Invert -> Principled BSDF Alpha
        links.new(tex_image.outputs['Color'], color_ramp.inputs['Fac'])
        links.new(color_ramp.outputs['Color'], invert.inputs['Color'])
        links.new(invert.outputs['Color'], bsdf.inputs['Alpha'])
        
        # Also connect Image Texture directly to Base Color for the main texture
        links.new(tex_image.outputs['Color'], bsdf.inputs['Base Color'])
        
        # Connect BSDF to output
        links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
        
        # IMPORTANT: Add modifiers in the correct hierarchical order
        # Step 6: Add subdivision surface modifier FIRST
        subsurf_mod = plane.modifiers.new(name="Subdivision", type='SUBSURF')
        subsurf_mod.subdivision_type = 'SIMPLE'
        subsurf_mod.levels = props.subdivision_levels
        subsurf_mod.render_levels = props.subdivision_levels
        
        # Step 7: Add displacement modifier SECOND
        displacement_mod = plane.modifiers.new(name="Displacement", type='DISPLACE')
        displacement_mod.strength = props.displacement_strength
        displacement_mod.mid_level = props.displacement_midlevel
        
        # Create displacement texture
        displacement_texture = bpy.data.textures.new("DisplacementTex", type='IMAGE')
        displacement_texture.image = image
        displacement_mod.texture = displacement_texture
        
        # Step 8: Add smooth corrective modifier THIRD
        smooth_mod = plane.modifiers.new(name="CorrectiveSmooth", type='CORRECTIVE_SMOOTH')
        smooth_mod.factor = props.smooth_factor
        smooth_mod.iterations = props.smooth_iterations
        smooth_mod.scale = 1.000
        smooth_mod.smooth_type = 'SIMPLE'
        
        # Handle version compatibility for smooth modifier
        try:
            smooth_mod.only_smooth = True
        except AttributeError:
            try:
                smooth_mod.use_only_smooth = True
            except AttributeError:
                print("Note: 'only_smooth' property not available in this Blender version")
        
        # Apply smooth shading to the mesh
        bpy.ops.object.select_all(action='DESELECT')
        plane.select_set(True)
        context.view_layer.objects.active = plane
        bpy.ops.object.shade_smooth()
        
        # Set viewport shading to Material to see the result
        for area in bpy.context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.shading.type = 'MATERIAL'
        
        operator.report({'INFO'}, f"Image plane setup completed: {plane.name}")
        return {'FINISHED'}
        
    except Exception as e:
        operator.report({'ERROR'}, f"Error setting up image plane: {str(e)}")
        import traceback
        traceback.print_exc()
        return {'CANCELLED'}


class IMAGEPLANE_PT_panel(Panel):
    """Panel for Image Plane Setup"""
    bl_label = "Image Plane Setup"
    bl_idname = "IMAGEPLANE_PT_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tools"
    
    def draw(self, context):
        layout = self.layout
        
        # Single button that does everything
        layout.operator("imageplane.setup", text="Select Image and Setup", icon='FILE_IMAGE')
        
        # Settings that will be used when creating the plane
        box = layout.box()
        box.label(text="Creation Settings:", icon='SETTINGS')
        
        box.prop(context.scene.image_plane_props, "subdivisions")
        box.prop(context.scene.image_plane_props, "subdivision_levels")
        box.prop(context.scene.image_plane_props, "displacement_strength")
        box.prop(context.scene.image_plane_props, "displacement_midlevel")
        box.prop(context.scene.image_plane_props, "smooth_factor")
        box.prop(context.scene.image_plane_props, "smooth_iterations")


classes = (
    ImagePlaneProperties,
    IMAGEPLANE_OT_setup,
    IMAGEPLANE_PT_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    bpy.types.Scene.image_plane_props = bpy.props.PointerProperty(type=ImagePlaneProperties)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    
    del bpy.types.Scene.image_plane_props


if __name__ == "__main__":
    register()