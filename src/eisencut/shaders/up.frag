in vec2 uv;out vec4 o;uniform sampler2D s,base;uniform float k;
void main(){vec2 p=1./vec2(textureSize(s,0));vec4 c=vec4(0);for(int x=-1;x<=1;x++)for(int y=-1;y<=1;y++)c+=texture(s,uv+p*vec2(x,y)*1.1)*(x==0?2.:1.)*(y==0?2.:1.);o=texture(base,uv)+c/16.*k;}
