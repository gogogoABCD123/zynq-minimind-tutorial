/* Command line front end for the MiniMind2-Small C engine.
 *
 * Reads a token id list from stdin (one id per line), runs greedy decoding, and
 * writes the generated token ids to stdout (one per line). The Python driver
 * owns tokenization, sampling, and all user-facing text.
 */
#include "minimind.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    const char *weights_dir = argc > 1 ? argv[1] : "weights";
    int max_new = argc > 2 ? atoi(argv[2]) : 64;
    int max_seq = argc > 3 ? atoi(argv[3]) : 512;

    ModelConfig cfg;
    if (model_load(weights_dir, &cfg) != 0) {
        fprintf(stderr, "model load failed\n");
        return 1;
    }
    fprintf(stderr, "loaded: layers=%d hidden=%d heads=%d kv_heads=%d vocab=%d\n",
            cfg.n_layers, cfg.hidden, cfg.n_heads, cfg.n_kv_heads, cfg.vocab);

    KVCache cache;
    if (kvcache_init(&cache, max_seq) != 0) {
        fprintf(stderr, "kv cache alloc failed\n");
        return 1;
    }

    float *logits = (float *)malloc((size_t)cfg.vocab * sizeof(float));
    if (!logits) {
        fprintf(stderr, "logit alloc failed\n");
        return 1;
    }

    /* Read prompt token ids. */
    int *prompt = (int *)malloc((size_t)max_seq * sizeof(int));
    int prompt_len = 0;
    long value;
    while (prompt_len < max_seq && scanf("%ld", &value) == 1) {
        prompt[prompt_len++] = (int)value;
    }
    if (prompt_len == 0) {
        fprintf(stderr, "no prompt tokens on stdin\n");
        return 1;
    }
    fprintf(stderr, "prompt tokens: %d\n", prompt_len);

    int position = 0;
    for (int i = 0; i < prompt_len; i++) {
        model_forward(prompt[i], position, &cache, logits);
        position++;
    }

    for (int step = 0; step < max_new; step++) {
        int next = model_argmax(logits, cfg.vocab);
        printf("%d\n", next);
        fflush(stdout);
        if (next == 2) break; /* Hugging Face eos_token_id */
        if (position >= cache.max_seq) break;
        model_forward(next, position, &cache, logits);
        position++;
    }

    free(logits);
    free(prompt);
    kvcache_free(&cache);
    model_free();
    return 0;
}
