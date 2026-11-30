#include <workshop/concurrency/thread_pool.hpp>

#include <stdexcept>

namespace workshop::concurrency {

namespace {

PoolObserver& silent_observer() {
    static PoolObserver observer;
    return observer;
}

} // namespace

ThreadPool::ThreadPool(PoolOptions options, PoolObserver* observer)
    : queue_{options.queue_capacity}, observer_{observer ? *observer : silent_observer()} {
    if (options.workers == 0 || options.queue_capacity == 0) {
        throw std::invalid_argument{"a pool needs at least one worker and one queue slot"};
    }

    workers_.reserve(options.workers);
    for (std::size_t worker = 0; worker < options.workers; ++worker) {
        workers_.emplace_back([this, worker] { work(worker); });
    }
}

ThreadPool::~ThreadPool() { shutdown(); }

void ThreadPool::enqueue(Task task) {
    std::scoped_lock lock{submit_mutex_};

    if (stopping_) {
        throw std::logic_error{"the pool is shutting down"};
    }

    ++submitted_;
    queue_.push(std::move(task));
}

void ThreadPool::shutdown() {
    {
        std::scoped_lock lock{submit_mutex_};

        if (stopping_) {
            return;
        }
        stopping_ = true;

        // One pill per worker, queued after the tasks, so every task still runs
        for (std::size_t i = 0; i < workers_.size(); ++i) {
            queue_.push(std::nullopt);
        }
    }

    workers_.clear();
}

void ThreadPool::work(std::size_t worker) {
    while (auto task = queue_.pop()) {
        observer_.on_task_started(worker);

        const auto started = std::chrono::steady_clock::now();
        (*task)();
        const auto busy = std::chrono::steady_clock::now() - started;

        ++completed_;
        observer_.on_task_finished(worker, busy);
    }

    observer_.on_worker_stopped(worker);
}

PoolStats ThreadPool::stats() const {
    return {
        .submitted = submitted_.load(),
        .completed = completed_.load(),
        .queued = queue_.size(),
    };
}

} // namespace workshop::concurrency
