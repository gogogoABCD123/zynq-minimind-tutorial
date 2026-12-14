/* MiniMind2-Small inference engine in portable C.
 *
 * Architecture matches Hugging Face `LlamaForCausalLM` as used by
 * jingyaogong/MiniMind2-Small: hidden 512, 8 layers, 8 query heads, 2 KV
 * heads (GQA), FFN 1408, RMSNorm eps 1e-5, RoPE theta 1e6, vocab 6400,
 * tie_word_embeddings. Weights are supplied as raw little-endian fp32 files
 * produced by tools/export_weights.py, which also writes model_config.txt.
 *
 * RoPE follows the Hugging Face "rotate_half" convention: the vector is
 * split into halves, the first half rotates against the second, and the
 * halves are concatenated again.
 */
#include "minimind.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static ModelConfig g_cfg;
static Model g_model;

const ModelConfig *model_config(void) { return &g_cfg; }

static int read_text_file(const char *path, char *buf, size_t cap) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    size_t n = fread(buf, 1, cap - 1, f);
    fclose(f);
    buf[n] = '\0';
    return 0;
}

static int read_floats(const char *path, float *dst, size_t count) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    size_t got = fread(dst, sizeof(float), count, f);
    fclose(f);
    return got == count ? 0 : -1;
}

static float *load_tensor(const char *dir, const char *name, size_t count) {
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.bin", dir, name);
    float *data = (float *)calloc(count, sizeof(float));
    if (!data) return NULL;
    if (read_floats(path, data, count) != 0) {
        fprintf(stderr, "failed to read tensor: %s\n", path);
        free(data);
        return NULL;
    }
    return data;
}

int model_load(const char *weights_dir, ModelConfig *cfg_out) {
    char cfg_path[512];
    snprintf(cfg_path, sizeof(cfg_path), "%s/model_config.txt", weights_dir);
    char text[1024];
    if (read_text_file(cfg_path, text, sizeof(text)) != 0) {
        fprintf(stderr, "missing model_config.txt in %s\n", weights_dir);
        return -1;
    }
    g_cfg.hidden = 0; g_cfg.n_layers = 0; g_cfg.n_heads = 0; g_cfg.n_kv_heads = 0;
    g_cfg.ffn_hidden = 0; g_cfg.vocab = 0;
    g_cfg.rope_theta = 10000.0f; g_cfg.rms_eps = 1e-5f;
    const char *p = text;
    while ((p = strchr(p, '=')) != NULL) {
        char key[64];
        const char *ks = p;
        while (ks > text && ks[-1] != '\n') ks--;
        size_t klen = (size_t)(p - ks);
        if (klen >= sizeof(key)) klen = sizeof(key) - 1;
        memcpy(key, ks, klen);
        key[klen] = '\0';
        double value = strtod(p + 1, NULL);
        if (strcmp(key, "hidden") == 0) g_cfg.hidden = (int)value;
        else if (strcmp(key, "n_layers") == 0) g_cfg.n_layers = (int)value;
        else if (strcmp(key, "n_heads") == 0) g_cfg.n_heads = (int)value;
        else if (strcmp(key, "n_kv_heads") == 0) g_cfg.n_kv_heads = (int)value;
        else if (strcmp(key, "ffn_hidden") == 0) g_cfg.ffn_hidden = (int)value;
        else if (strcmp(key, "vocab") == 0) g_cfg.vocab = (int)value;
        else if (strcmp(key, "rope_theta") == 0) g_cfg.rope_theta = (float)value;
        else if (strcmp(key, "rms_eps") == 0) g_cfg.rms_eps = (float)value;
        p++;
    }
    if (g_cfg.hidden <= 0 || g_cfg.n_layers <= 0 || g_cfg.vocab <= 0) {
        fprintf(stderr, "incomplete model_config.txt\n");
        return -1;
    }
    g_cfg.head_dim = g_cfg.hidden / g_cfg.n_heads;

    const size_t hidden = (size_t)g_cfg.hidden;
    const size_t kv_dim = (size_t)g_cfg.n_kv_heads * g_cfg.head_dim;
    const size_t L = (size_t)g_cfg.n_layers;
    const size_t ffn = (size_t)g_cfg.ffn_hidden;

    g_model.embed = load_tensor(weights_dir, "embed_tokens", (size_t)g_cfg.vocab * hidden);
    g_model.final_norm = load_tensor(weights_dir, "final_norm", hidden);
    g_model.attn_norm = load_tensor(weights_dir, "attn_norm", L * hidden);
    g_model.mlp_norm = load_tensor(weights_dir, "mlp_norm", L * hidden);
    g_model.attn_q = load_tensor(weights_dir, "attn_q", L * hidden * hidden);
    g_model.attn_k = load_tensor(weights_dir, "attn_k", L * kv_dim * hidden);
    g_model.attn_v = load_tensor(weights_dir, "attn_v", L * kv_dim * hidden);
    g_model.attn_o = load_tensor(weights_dir, "attn_o", L * hidden * hidden);
    g_model.mlp_gate = load_tensor(weights_dir, "mlp_gate", L * ffn * hidden);
    g_model.mlp_up = load_tensor(weights_dir, "mlp_up", L * ffn * hidden);
    g_model.mlp_down = load_tensor(weights_dir, "mlp_down", L * hidden * ffn);
    if (!g_model.embed || !g_model.final_norm || !g_model.attn_norm || !g_model.mlp_norm || !g_model.attn_q ||
        !g_model.attn_k || !g_model.attn_v || !g_model.attn_o || !g_model.mlp_gate ||
        !g_model.mlp_up || !g_model.mlp_down) {
        model_free();
        return -1;
    }
    if (cfg_out) *cfg_out = g_cfg;
    return 0;
}

void model_free(void) {
    free(g_model.embed);
    free(g_model.final_norm);
    free(g_model.attn_norm);
    free(g_model.mlp_norm);
    free(g_model.attn_q);
    free(g_model.attn_k);
    free(g_model.attn_v);
    free(g_model.attn_o);
    free(g_model.mlp_gate);
    free(g_model.mlp_up);
    free(g_model.mlp_down);
    memset(&g_model, 0, sizeof(g_model));
}

int kvcache_init(KVCache *cache, int max_seq) {
    const size_t kv_dim = (size_t)g_cfg.n_kv_heads * g_cfg.head_dim;
    cache->k = (float *)calloc((size_t)g_cfg.n_layers * max_seq * kv_dim, sizeof(float));
    cache->v = (float *)calloc((size_t)g_cfg.n_layers * max_seq * kv_dim, sizeof(float));
    cache->max_seq = max_seq;
    if (!cache->k || !cache->v) return -1;
    return 0;
}

void kvcache_free(KVCache *cache) {
    free(cache->k);
    free(cache->v);
    cache->k = NULL;
    cache->v = NULL;
}

static void rmsnorm(const float *x, const float *w, float *out, int n, float eps) {
    double ss = 0.0;
    for (int i = 0; i < n; i++) ss += (double)x[i] * x[i];
    float inv = 1.0f / sqrtf((float)(ss / n) + eps);
    for (int i = 0; i < n; i++) out[i] = x[i] * inv * w[i];
}

/* Hugging Face rotate_half convention: split into halves, rotate, recombine. */
static void rope_hf(float *vec, int head_dim, int pos, float theta) {
    int half = head_dim / 2;
    for (int i = 0; i < half; i++) {
        float freq = 1.0f / powf(theta, (2.0f * (float)i) / (float)head_dim);
        float angle = (float)pos * freq;
        float c = cosf(angle), s = sinf(angle);
        float x0 = vec[i];
        float x1 = vec[i + half];
        vec[i] = x0 * c - x1 * s;
        vec[i + half] = x0 * s + x1 * c;
    }
}

static void softmax_inplace(float *v, int n) {
    float max = v[0];
    for (int i = 1; i < n; i++) if (v[i] > max) max = v[i];
    double sum = 0.0;
    for (int i = 0; i < n; i++) { v[i] = expf(v[i] - max); sum += v[i]; }
    float inv = (float)(1.0 / sum);
    for (int i = 0; i < n; i++) v[i] *= inv;
}

static void matvec(const float *w, const float *x, float *out, int out_dim, int in_dim) {
#ifdef BOARD_MV
    if (board_mv(w,x,out,out_dim,in_dim)) return;
#endif
    for (int o = 0; o < out_dim; o++) {
        const float *row = w + (size_t)o * in_dim;
        double acc = 0.0;
        for (int i = 0; i < in_dim; i++) acc += (double)row[i] * x[i];
        out[o] = (float)acc;
    }
}

void model_forward(int token, int position, KVCache *cache, float *logits) {
    const int hidden = g_cfg.hidden;
    const int head_dim = g_cfg.head_dim;
    const int kv_dim = g_cfg.n_kv_heads * head_dim;
    const int n_rep = g_cfg.n_heads / g_cfg.n_kv_heads;

    float *x = (float *)malloc((size_t)hidden * sizeof(float));
    float *xb = (float *)malloc((size_t)hidden * sizeof(float));
    float *xb2 = (float *)malloc((size_t)hidden * sizeof(float));
    float *q = (float *)malloc((size_t)hidden * sizeof(float));
    float *attn_out = (float *)malloc((size_t)hidden * sizeof(float));
    float *ff = (float *)malloc((size_t)g_cfg.ffn_hidden * sizeof(float));
    float *gate = (float *)malloc((size_t)g_cfg.ffn_hidden * sizeof(float));
    float *kv = (float *)malloc((size_t)kv_dim * sizeof(float));
    float *kbuf = (float *)malloc((size_t)kv_dim * sizeof(float));
    float *vbuf = (float *)malloc((size_t)kv_dim * sizeof(float));
    float *scores = (float *)malloc((size_t)cache->max_seq * sizeof(float));
    if (!x || !xb || !xb2 || !q || !attn_out || !ff || !gate || !kv || !kbuf || !vbuf || !scores) {
        free(x); free(xb); free(xb2); free(q); free(attn_out);
        free(ff); free(gate); free(kv); free(kbuf); free(vbuf); free(scores);
        return;
    }

    memcpy(x, g_model.embed + (size_t)token * hidden, (size_t)hidden * sizeof(float));

    for (int l = 0; l < g_cfg.n_layers; l++) {
        rmsnorm(x, g_model.attn_norm + (size_t)l * hidden, xb, hidden, g_cfg.rms_eps);

        matvec(g_model.attn_q + (size_t)l * hidden * hidden, xb, q, hidden, hidden);
        matvec(g_model.attn_k + (size_t)l * kv_dim * hidden, xb, kbuf, kv_dim, hidden);
        matvec(g_model.attn_v + (size_t)l * kv_dim * hidden, xb, vbuf, kv_dim, hidden);

        float *kcache = cache->k + ((size_t)l * cache->max_seq + position) * kv_dim;
        float *vcache = cache->v + ((size_t)l * cache->max_seq + position) * kv_dim;
        memcpy(kcache, kbuf, (size_t)kv_dim * sizeof(float));
        memcpy(vcache, vbuf, (size_t)kv_dim * sizeof(float));

        for (int h = 0; h < g_cfg.n_heads; h++) {
            rope_hf(q + h * head_dim, head_dim, position, g_cfg.rope_theta);
        }
        for (int h = 0; h < g_cfg.n_kv_heads; h++) {
            rope_hf(kcache + h * head_dim, head_dim, position, g_cfg.rope_theta);
        }

        const int past = position + 1;
        const float scale = 1.0f / sqrtf((float)head_dim);
        for (int h = 0; h < g_cfg.n_heads; h++) {
            const int kv_head = h / n_rep;
            const float *qhead = q + h * head_dim;
            for (int t = 0; t < past; t++) {
                const float *krow = cache->k + ((size_t)l * cache->max_seq + t) * kv_dim
                                 + kv_head * head_dim;
                double dot = 0.0;
                for (int d = 0; d < head_dim; d++) dot += (double)qhead[d] * krow[d];
                scores[t] = (float)dot * scale;
            }
            softmax_inplace(scores, past);
            for (int d = 0; d < head_dim; d++) {
                double acc = 0.0;
                for (int t = 0; t < past; t++) {
                    const float *vrow = cache->v + ((size_t)l * cache->max_seq + t) * kv_dim
                                     + kv_head * head_dim;
                    acc += (double)scores[t] * vrow[d];
                }
                attn_out[h * head_dim + d] = (float)acc;
            }
        }

        matvec(g_model.attn_o + (size_t)l * hidden * hidden, attn_out, xb2, hidden, hidden);
        for (int i = 0; i < hidden; i++) x[i] += xb2[i];

        rmsnorm(x, g_model.mlp_norm + (size_t)l * hidden, xb, hidden, g_cfg.rms_eps);
        matvec(g_model.mlp_gate + (size_t)l * g_cfg.ffn_hidden * hidden, xb, gate, g_cfg.ffn_hidden, hidden);
        matvec(g_model.mlp_up + (size_t)l * g_cfg.ffn_hidden * hidden, xb, ff, g_cfg.ffn_hidden, hidden);
        for (int i = 0; i < g_cfg.ffn_hidden; i++) {
            /* SwiGLU: silu(gate) * up, with silu(x) = x / (1 + exp(-x)). */
            float g = gate[i];
            float silu = g / (1.0f + expf(-g));
            ff[i] = silu * ff[i];
        }
        matvec(g_model.mlp_down + (size_t)l * hidden * g_cfg.ffn_hidden, ff, xb2, hidden, g_cfg.ffn_hidden);
        for (int i = 0; i < hidden; i++) x[i] += xb2[i];
    }

    /* Final RMSNorm, then the tied output projection (embedding matrix). */
    rmsnorm(x, g_model.final_norm, xb, hidden, g_cfg.rms_eps);
    matvec(g_model.embed, xb, logits, g_cfg.vocab, hidden);

    free(x); free(xb); free(xb2); free(q); free(attn_out);
    free(ff); free(gate); free(kv); free(kbuf); free(vbuf); free(scores);
}

int model_argmax(const float *logits, int n) {
    int best = 0;
    float best_val = logits[0];
    for (int i = 1; i < n; i++) {
        if (logits[i] > best_val) { best_val = logits[i]; best = i; }
    }
    return best;
}
