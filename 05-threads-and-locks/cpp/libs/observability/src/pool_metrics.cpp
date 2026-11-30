#include <workshop/observability/pool_metrics.hpp>

#include <print>

namespace workshop::observability {

PoolMetrics::PoolMetrics(std::size_t workers) : workers_(workers) {}

void PoolMetrics::on_task_finished(std::size_t worker, std::chrono::nanoseconds busy) {
    ++workers_[worker].tasks;
    workers_[worker].busy_ns += busy.count();
}

void PoolMetrics::on_worker_stopped(std::size_t worker) {
    log_.info("worker {} stopped after {} tasks", worker, workers_[worker].tasks.load());
}

void PoolMetrics::print_summary(std::chrono::nanoseconds wall_time) const {
    std::println("{:>6} {:>7} {:>6}", "worker", "tasks", "busy");

    for (std::size_t worker = 0; worker < workers_.size(); ++worker) {
        const auto busy = static_cast<double>(workers_[worker].busy_ns.load());
        std::println("{:>6} {:>7} {:>5.0f}%", worker, workers_[worker].tasks.load(),
                     100.0 * busy / static_cast<double>(wall_time.count()));
    }
}

} // namespace workshop::observability
