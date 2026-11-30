// Screen-space crepuscular rays toward sunPos (in 0..1 screen coordinates).
void main()
{
	vec2 uv = TexCoord;
	vec4 base = texture(InputTexture, uv);
	if (sunVis <= 0.001 || strength <= 0.0)
	{
		FragColor = base;
		return;
	}
	const int SAMPLES = 32;
	vec2 delta = (uv - sunPos) * (0.85 / float(SAMPLES));
	vec2 p = uv;
	float decay = 1.0;
	vec3 acc = vec3(0.0);
	for (int i = 0; i < SAMPLES; i++)
	{
		p -= delta;
		vec3 s = texture(InputTexture, clamp(p, vec2(0.001), vec2(0.999))).rgb;
		float l = max(dot(s, vec3(0.299, 0.587, 0.114)) - 0.62, 0.0);
		acc += s * l * decay;
		decay *= 0.955;
	}
	acc /= float(SAMPLES);
	vec2 dd = (uv - sunPos) * vec2(1.6, 1.0);
	float falloff = 1.0 / (1.0 + dot(dd, dd) * 6.0);
	FragColor = vec4(base.rgb + acc * vec3(1.0, 0.72, 0.45) * sunVis * strength * 4.0 * falloff, base.a);
}
