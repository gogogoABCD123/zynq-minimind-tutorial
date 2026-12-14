#include <stdint.h>
#define BOARD_MV
static int board_mv(const float *,const float *,float *,unsigned,unsigned);
#include "../src/minimind.c"

// First two words: status and output length. Inputs at word 64.
static volatile unsigned *const box = (volatile unsigned *)0x01000000;
static unsigned cursor;
static int board_mv(const float *w,const float *x,float *y,unsigned m,unsigned n) {
    if (!box[63]) return 0;
    volatile unsigned *ip=(volatile unsigned*)0x43c00000;
    ip[4]=(uintptr_t)w/4; ip[6]=(uintptr_t)x/4; ip[8]=(uintptr_t)y/4;
    ip[10]=m; ip[12]=n;
    asm volatile("dsb" ::: "memory");
    ip[0]=1;
    for(unsigned i=0;i<100000000;i++) if(ip[0]&2) {
        asm volatile("dsb" ::: "memory");
        box[3]++;
        return 1;
    }
    box[0]=0xdead0001;
    for(;;) asm volatile("nop");
}
void *__wrap_malloc(size_t n) {
    unsigned p = cursor;
    cursor += (n+15)&~15u;
    return (void *)p;
}
void __wrap_free(void *p) { (void)p; }

__attribute__((naked,section(".entry"))) void start(void) {
    asm volatile("cpsid if\n ldr sp,=0x00f00000\n"
        "mrc p15,0,r0,c1,c0,2\n orr r0,r0,#0xf00000\n mcr p15,0,r0,c1,c0,2\n isb\n"
        "mov r0,#0x40000000\n vmsr fpexc,r0\n"
        "mov r0,#0\n mcr p15,0,r0,c7,c5,0\n dsb\n isb\n"
        "mrc p15,0,r0,c1,c0,0\n orr r0,r0,#4096\n mcr p15,0,r0,c1,c0,0\n isb\n b infer");
}
void infer(void) {
    g_cfg=(ModelConfig){8,512,8,2,64,1408,6400,1e6f,1e-5f};
    float *w=(float*)0x02000000;
#define LOAD(field,n) g_model.field=w; w+=(n)
    LOAD(embed,6400*512); LOAD(final_norm,512);
    LOAD(attn_norm,4096); LOAD(attn_q,8*512*512);
    LOAD(attn_k,8*128*512); LOAD(attn_v,8*128*512); LOAD(attn_o,8*512*512);
    LOAD(mlp_norm,4096); LOAD(mlp_gate,8*1408*512);
    LOAD(mlp_up,8*1408*512); LOAD(mlp_down,8*1408*512);
    KVCache kv={(float*)0x01100000,(float*)0x01200000,128};
    float logits[6400];
    unsigned n=box[64],limit=box[65],next=0,count=0;
    box[1]=box[2]=box[3]=0;
    box[0]=1;
    if(n && n<=96 && limit && limit<=32) {
        for(unsigned i=0;i<n+limit-1;i++) {
            if(i<n) next=box[66+i];
            if(next>=6400) break;
            cursor=0x01400000;
            model_forward(next,i,&kv,logits);
            box[2]=i+1;
            if(i+1<n) continue;
            next=model_argmax(logits,6400);
            box[4+count++]=next;
            box[1]=count;
            if(next==2) break;
        }
    }
    box[0]=0x4d4d0001;
    asm volatile("dsb");
    for(;;) asm volatile("nop");
}
