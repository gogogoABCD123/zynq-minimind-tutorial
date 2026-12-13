#ifndef MINIMIND_H
#define MINIMIND_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int n_layers;
    int hidden;
    int n_heads;
    int n_kv_heads;
    int head_dim;
    int ffn_hidden;
    int vocab;
    float rope_theta;
    float rms_eps;
} ModelConfig;

typedef struct {
    float *embed;
    float *final_norm;    /* [hidden] */
    float *attn_norm;
    float *attn_q;    /* [n_layers][hidden][hidden] */
    float *attn_k;    /* [n_layers][kv_dim][hidden] */
    float *attn_v;    /* [n_layers][kv_dim][hidden] */
    float *attn_o;    /* [n_layers][hidden][hidden] */
    float *mlp_norm;
    float *mlp_gate;  /* [n_layers][ffn][hidden] */
    float *mlp_up;    /* [n_layers][ffn][hidden] */
    float *mlp_down;  /* [n_layers][hidden][ffn] */
} Model;

typedef struct {
    float *k;  /* [n_layers][max_seq][kv_dim] */
    float *v;
    int max_seq;
} KVCache;

/* Load weights from a directory of raw little-endian fp32 tensor files. */
int model_load(const char *weights_dir, ModelConfig *cfg_out);
void model_free(void);

int kvcache_init(KVCache *cache, int max_seq);
void kvcache_free(KVCache *cache);

/* Run one token; fills `logits` with vocab_size values. */
void model_forward(int token, int position, KVCache *cache, float *logits);
int model_argmax(const float *logits, int n);

const ModelConfig *model_config(void);

#ifdef __cplusplus
}
#endif

#endif /* MINIMIND_H */
