/* Dump the full logit vector for one prompt so it can be compared with
 * the Hugging Face reference implementation.
 *
 * Usage: minimind_dump <weights_dir> <prompt_ids...>
 * Writes: {"top1": n, "logits": [floats]} to stdout.
 */
#include "minimind.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "usage: %s <weights_dir> <token_id...>\n", argv[0]);
        return 2;
    }
    ModelConfig cfg;
    if (model_load(argv[1], &cfg) != 0) {
        fprintf(stderr, "model load failed\n");
        return 1;
    }
    int n_prompt = argc - 2;
    if (n_prompt > cfg.vocab) return 2;
    KVCache cache;
    if (kvcache_init(&cache, n_prompt + 4) != 0) return 1;
    float *logits = (float *)malloc((size_t)cfg.vocab * sizeof(float));
    if (!logits) return 1;

    for (int i = 0; i < n_prompt; i++) {
        model_forward(atoi(argv[2 + i]), i, &cache, logits);
    }

    int top1 = model_argmax(logits, cfg.vocab);
    printf("{\"top1\": %d, \"logits\": [", top1);
    for (int i = 0; i < cfg.vocab; i++) {
        printf("%s%.6f", i ? "," : "", logits[i]);
    }
    printf("]}\n");

    free(logits);
    kvcache_free(&cache);
    model_free();
    return 0;
}
