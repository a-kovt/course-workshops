#pragma once

#include <workshop/concurrency/thread_pool.hpp>
#include <workshop/observability/logger.hpp>

#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace workshop::observability {

// Counts tasks and busy time per worker and logs when a worker stops
class PoolMetrics final : public concurrency::PoolObserver {
public:
    explicit PoolMetrics(std::size_t workers);

    void on_task_finished(std::size_t worker, std::chrono::nanoseconds busy) override;
    void on_worker_stopped(std::size_t worker) override;

    // Tasks and busy share of each worker over the given wall time
    void print_summary(std::chrono::nanoseconds wall_time) const;

private:
    struct Worker {
        std::atomic<std::int64_t> tasks{0};
        std::atomic<std::int64_t> busy_ns{0};
    };

    std::vector<Worker> workers_;
    Logger log_{"pool"};
};

} // namespace workshop::observability
