#version 330
in vec4 pos;in vec2 tc;in vec4 col;in vec4 fx;in vec4 box;out vec2 t;out vec4 c;out vec4 f;flat out vec4 b;
void main(){t=tc;c=col;f=fx;b=box;gl_Position=pos;}
