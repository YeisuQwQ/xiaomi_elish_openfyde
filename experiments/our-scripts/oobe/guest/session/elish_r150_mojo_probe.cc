#include <cstdint>
#include <cstdio>
#include <cstring>

#include "mojo/core/embedder/embedder.h"
#include "mojo/public/c/system/functions.h"
#include "mojo/public/c/system/message_pipe.h"

int main() {
    mojo::core::EnableMojoIpcz();
    mojo::core::Init();
    if (!mojo::core::IsMojoIpczEnabled()) return 1;
    MojoHandle a = MOJO_HANDLE_INVALID;
    MojoHandle b = MOJO_HANDLE_INVALID;
    if (MojoCreateMessagePipe(nullptr, &a, &b) != MOJO_RESULT_OK) return 2;
    MojoMessageHandle out;
    if (MojoCreateMessage(nullptr, &out) != MOJO_RESULT_OK) return 3;
    constexpr char payload[] = "elish-150-ipcz";
    MojoAppendMessageDataOptions options{sizeof(options), MOJO_APPEND_MESSAGE_DATA_FLAG_COMMIT_SIZE};
    void* bytes = nullptr;
    uint32_t size = 0;
    if (MojoAppendMessageData(out, sizeof(payload), nullptr, 0, &options, &bytes, &size) != MOJO_RESULT_OK ||
        size < sizeof(payload) || bytes == nullptr) return 4;
    std::memcpy(bytes, payload, sizeof(payload));
    if (MojoWriteMessage(a, out, nullptr) != MOJO_RESULT_OK) return 5;
    MojoMessageHandle in;
    if (MojoReadMessage(b, nullptr, &in) != MOJO_RESULT_OK) return 6;
    bytes = nullptr;
    size = 0;
    if (MojoGetMessageData(in, nullptr, &bytes, &size, nullptr, nullptr) != MOJO_RESULT_OK ||
        size != sizeof(payload) || bytes == nullptr || std::memcmp(bytes, payload, size)) return 7;
    if (MojoDestroyMessage(in) != MOJO_RESULT_OK || MojoClose(a) != MOJO_RESULT_OK || MojoClose(b) != MOJO_RESULT_OK) {
        return 8;
    }
    mojo::core::ShutDown();
    std::puts("Mojo IPCz message-pipe roundtrip passed");
    return 0;
}
