#pragma once

#include <workshop/concurrency/bounded_queue.hpp>

#include <atomic>
#include <chrono>
#include <concepts>
#include <cstddef>
#include <functional>
#include <future>
#include <mutex>
#include <optional>
#include <thread>
#include <type_traits>
#include <utility>
#include <vector>

namespace workshop::concurrency {

// Hooks for logs and metrics. The pool calls them from worker threads.
class PoolObserver {
public:
    virtual ~PoolObserver() = default;

    virtual void on_task_started(std::size_t /*worker*/) {}
    virtual void on_task_finished(std::size_t /*worker*/, std::chrono::nanoseconds /*busy*/) {}
    virtual void on_worker_stopped(std::size_t /*worker*/) {}
};

struct PoolOptions {
    std::size_t workers = std::thread::hardware_concurrency();
    std::size_t queue_capacity = 64;
};

struct PoolStats {
    std::size_t submitted = 0;
    std::size_t completed = 0;
    std::size_t queued = 0;
};

// A fixed number of worker threads that take tasks from a bounded queue.
// A full queue blocks submit, which slows producers down instead of growing memory.
class ThreadPool {
public:
    explicit ThreadPool(PoolOptions options, PoolObserver* observer = nullptr);
    ~ThreadPool();

    ThreadPool(const ThreadPool&) = delete("a pool owns its threads");
    ThreadPool& operator=(const ThreadPool&) = delete("a pool owns its threads");

    template <std::invocable F>
    [[nodiscard]] std::future<std::invoke_result_t<F>> submit(F function) {
        std::packaged_task<std::invoke_result_t<F>()> task{std::move(function)};
        auto result = task.get_future();
        enqueue(Task{std::move(task)});
        return result;
    }

    // Runs the tasks already queued, then stops every worker and waits for it
    void shutdown();

    [[nodiscard]] PoolStats stats() const;
    [[nodiscard]] std::size_t workers() const noexcept { return workers_.size(); }

private:
    using Task = std::move_only_function<void()>;

    void enqueue(Task task);
    void work(std::size_t worker);

    // An empty optional is the poison pill that stops one worker
    BoundedQueue<std::optional<Task>> queue_;
    PoolObserver& observer_;
    std::vector<std::jthread> workers_;
    std::atomic<std::size_t> submitted_{0};
    std::atomic<std::size_t> completed_{0};

    // Held while checking the stop flag and queueing, so no task can land behind the pills
    std::mutex submit_mutex_;
    bool stopping_ = false;
};

} // namespace workshop::concurrency
