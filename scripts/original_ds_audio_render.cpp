// Front end for kode54/SSEQPlayer. The source ROM supplies the sequence, instruments and wave data.
#include "Player.h"
#include "SDAT.h"
#include "common.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <stdexcept>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int main(int argc, char **argv) {
    if (argc != 4 && argc != 5) return 2;
    try {
        std::ifstream input(argv[1], std::ios::binary | std::ios::ate);
        const auto length = input.tellg();
        if (length <= 0 || length > (64 << 20)) return 2;
        input.seekg(0);
        std::vector<uint8_t> bytes(static_cast<size_t>(length));
        input.read(reinterpret_cast<char *>(bytes.data()), length);
        if (!input) return 2;
        PseudoFile file;
        file.data = &bytes;
        const auto sequence = static_cast<uint32_t>(std::stoul(argv[2]));
        auto word = [&bytes](size_t at) -> uint32_t {
            return static_cast<uint32_t>(bytes.at(at)) | (static_cast<uint32_t>(bytes.at(at+1)) << 8)
                 | (static_cast<uint32_t>(bytes.at(at+2)) << 16) | (static_cast<uint32_t>(bytes.at(at+3)) << 24);
        };
        const auto info = word(0x18);
        const auto table = info + word(info + 8);
        if (sequence >= word(table)) return 3;
        const auto relative = word(table + 4 + sequence * 4);
        if (!relative) return 3;
        const auto entry = info + relative;
        SDAT archive(file, sequence);
        if (!archive.sseq || archive.sseq->data.empty()) return 3;
        Player player;
        constexpr unsigned rate = 32768;
        player.sampleRate = rate;
        player.prio = bytes.at(entry + 7);
        player.sseqVol = Cnv_Sust(std::min<int>(bytes.at(entry + 6), 127));
        if (!player.Setup(archive.sseq.get())) return 4;
        // A sequence archive stores multiple entry points in one native event stream.
        // Keep the stream origin for absolute call/jump targets when starting a cue.
        if (argc == 5) {
            const auto entryOffset = std::stoul(argv[4]);
            if (entryOffset >= archive.sseq->data.size()) return 3;
            auto &track = player.tracks[player.trackIds[0]];
            track.pos = track.startPos + entryOffset;
        }
        const unsigned seconds = std::stoul(argv[3]);
        if (!seconds || seconds > 120) return 2;
#ifdef _WIN32
        _setmode(_fileno(stdout), _O_BINARY);
#endif
        constexpr unsigned block = 256;
        std::vector<uint8_t> buffer(block * 4);
        unsigned rendered = 0;
        unsigned tail = 0;
        while (rendered < seconds * rate) {
            player.GenerateSamples(buffer, 0, block);
            if (std::fwrite(buffer.data(), 1, buffer.size(), stdout) != buffer.size()) return 5;
            rendered += block;
            bool ended = true;
            for (unsigned i = 0; i < player.nTracks; ++i)
                ended &= player.tracks[player.trackIds[i]].state[TS_END];
            for (const auto &ch : player.channels)
                ended &= ch.state == CS_NONE;
            tail = ended ? tail + block : 0;
            if (tail >= rate / 8) break;
        }
        return 0;
    } catch (const std::exception &error) {
        std::fprintf(stderr, "%s\n", error.what());
        return 6;
    }
}
