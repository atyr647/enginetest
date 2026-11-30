// FTEQW showcase materials.
// World textures without an entry here get FTE's automatic material: textures/NAME.png plus
// NAME_norm (normal + height in alpha, used for offset/relief mapping), NAME_gloss (specular)
// and NAME_luma (fullbright/emissive), lit by the BSPX RGB+deluxe lightmap and realtime lights.

//------------------------------------------------------------------ sky
// Skybox from tools/gen_sky.py plus two scrolling, independently drifting cloud layers.
sky_dusk
{
	surfaceparm sky
	surfaceparm noimpact
	surfaceparm nolightmap
	skyparms gfx/env/dusk 512 -
	{
		map textures/sky/clouds1.png
		tcmod scale 2 2
		tcmod scroll 0.006 0.002
		blendfunc blend
	}
	{
		map textures/sky/clouds2.png
		tcmod scale 3.5 3.5
		tcmod scroll -0.003 0.007
		blendfunc blend
		rgbgen const ( 1 0.92 0.85 )
	}
}

//------------------------------------------------------------------ plaza water
// Moat/canal water: refraction + planar reflection + fresnel via FTE's altwater program
// (needs r_waterstyle 3; at r_waterstyle 1 it falls back to the classic warped texture).
*water_plaza
{
	surfaceparm nodlight
	surfaceparm nomarks
	surfaceparm trans
	diffusemap textures/water_plaza.png
	normalmap textures/water_plaza_norm.png
	program altwater#REFLECT#FRESNEL=4
	{
		map $refraction
	}
	{
		map $reflection
	}
	{
		map $ripplemap
	}
	{
		map $normalmap
	}
	{
		map $refractiondepth
	}
}

//------------------------------------------------------------------ models
models/lantern_paper
{
	// glowing oiled-paper shade: self-lit, tinted per instance via .colormod (rgbgen entity)
	cull disable
	surfaceparm nodlight
	{
		map models/lantern_paper.png
		rgbgen entity
	}
}

models/tree_leaves
{
	cull disable
	diffusemap models/tree_leaves.png
	normalmap models/tree_leaves_norm.png
	specularmap models/tree_leaves_gloss.png
	{
		program defaultskin#MASK=0.5
		map $diffuse
		alphafunc ge128
	}
}

models/banner_cloth
{
	cull disable
	diffusemap models/banner_cloth.png
	normalmap models/banner_cloth_norm.png
	specularmap models/banner_cloth_gloss.png
	{
		program defaultskin
		map $diffuse
	}
}

//------------------------------------------------------------------ misc
showcase/chain
{
	cull disable
	{
		map $whiteimage
		rgbgen const ( 0.05 0.045 0.04 )
	}
}
