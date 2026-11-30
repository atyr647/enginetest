// Retro mode: point-sample the scene down to ~retroheight vertical pixels and
// add a 4x4 Bayer ordered dither ahead of the palette tonemap.
void main()
{
	if (retro < 0.5)
	{
		FragColor = texture(InputTexture, TexCoord);
		return;
	}
	vec2 size = vec2(textureSize(InputTexture, 0));
	float block = max(1.0, floor(size.y / max(retroheight, 100.0)));
	vec2 px = floor(TexCoord * size / block);
	vec2 uv = (px + 0.5) * block / size;
	vec3 c = texture(InputTexture, uv).rgb;
	const float bayer[16] = float[16](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0,
	                                  3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);
	int x = int(mod(px.x, 4.0));
	int y = int(mod(px.y, 4.0));
	float d = (bayer[y * 4 + x] / 16.0 - 0.47) / 10.0;
	FragColor = vec4(max(c + d, vec3(0.0)), 1.0);
}
