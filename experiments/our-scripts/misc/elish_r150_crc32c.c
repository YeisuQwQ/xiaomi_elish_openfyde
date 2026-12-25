#include <stdint.h>
#include <stdio.h>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    FILE *file = fopen(argv[1], "rb");
    if (!file) return 2;
    static unsigned char buffer[1024 * 1024];
    uint32_t table[256];
    for (uint32_t i = 0; i < 256; ++i) {
        uint32_t crc = i;
        for (unsigned j = 0; j < 8; ++j)
            crc = (crc >> 1) ^ ((crc & 1) ? UINT32_C(0x82f63b78) : 0);
        table[i] = crc;
    }
    uint32_t crc = UINT32_MAX;
    size_t n;
    while ((n = fread(buffer, 1, sizeof(buffer), file)) > 0)
        for (size_t i = 0; i < n; ++i)
            crc = table[(crc ^ buffer[i]) & 255] ^ (crc >> 8);
    int status = ferror(file);
    if (fclose(file) || status) return 2;
    printf("%08x\n", crc ^ UINT32_MAX);
    return 0;
}
