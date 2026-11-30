// Counts primes below a limit by splitting the range into chunks and running them on a pool.
// Usage: pool_demo [workers] [queue capacity] [chunks]

#include <workshop/concurrency/thread_pool.hpp>
#include <workshop/observability/logger.hpp>
#include <workshop/observability/pool_metrics.hpp>

#include <charconv>
#include <chrono>
#include <cstdint>
#include <future>
#include <print>
#include <span>
#include <string_view>
#include <vector>

namespace {

using workshop::concurrency::PoolOptions;
using workshop::concurrency::ThreadPool;
using workshop::observability::Logger;
using workshop::observability::PoolMetrics;

constexpr std::int64_t limit = 5'000'000;

bool is_prime(std::int64_t n) {
    if (n < 2) {
        return false;
    }
    for (std::int64_t divisor = 2; divisor * divisor <= n; ++divisor) {
        if (n % divisor == 0) {
            return false;
        }
    }
    return true;
}

std::int64_t count_primes(std::int64_t from, std::int64_t to) {
    std::int64_t count = 0;
    for (auto n = from; n < to; ++n) {
        count += is_prime(n) ? 1 : 0;
    }
    return count;
}

std::size_t argument(std::span<char*> args, std::size_t index, std::size_t fallback) {
    if (index >= args.size()) {
        return fallback;
    }

    const std::string_view text{args[index]};
    std::size_t value = fallback;
    std::from_chars(text.data(), text.data() + text.size(), value);
    return value;
}

} // namespace

int main(int argc, char* argv[]) {
    const std::span args{argv, static_cast<std::size_t>(argc)};
    const PoolOptions options{
        .workers = argument(args, 1, std::thread::hardware_concurrency()),
        .queue_capacity = argument(args, 2, 8),
    };
    const auto chunks = static_cast<std::int64_t>(argument(args, 3, 200));

    const Logger log{"demo"};
    log.info("counting primes below {} in {} chunks on {} workers, queue of {}", limit, chunks,
             options.workers, options.queue_capacity);

    PoolMetrics metrics{options.workers};
    const auto started = std::chrono::steady_clock::now();

    std::int64_t primes = 0;
    {
        ThreadPool pool{options, &metrics};

        std::vector<std::future<std::int64_t>> results;
        const auto step = limit / chunks;
        for (std::int64_t chunk = 0; chunk < chunks; ++chunk) {
            const auto from = chunk * step;
            const auto to = chunk + 1 == chunks ? limit : from + step;

            // Blocks while the queue is full, so the producer runs at the speed of the workers
            results.push_back(pool.submit([from, to] { return count_primes(from, to); }));
        }
        log.info("all chunks submitted, {} still queued", pool.stats().queued);

        for (auto& result : results) {
            primes += result.get();
        }
    }

    const auto wall_time = std::chrono::steady_clock::now() - started;
    log.info("{} primes in {}", primes,
             std::chrono::duration_cast<std::chrono::milliseconds>(wall_time));

    metrics.print_summary(wall_time);
}
