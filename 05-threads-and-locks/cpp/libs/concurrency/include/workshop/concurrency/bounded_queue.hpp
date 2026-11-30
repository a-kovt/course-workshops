#pragma once

#include <condition_variable>
#include <cstddef>
#include <deque>
#include <mutex>
#include <utility>

namespace workshop::concurrency {

// A FIFO queue with a fixed capacity, shared by producers and consumers.
// push blocks while the queue is full, pop blocks while it is empty.
template <typename T>
class BoundedQueue {
public:
    explicit BoundedQueue(std::size_t capacity) : capacity_{capacity} {}

    BoundedQueue(const BoundedQueue&) = delete("share a queue by reference");
    BoundedQueue& operator=(const BoundedQueue&) = delete("share a queue by reference");

    void push(T item) {
        std::unique_lock lock{mutex_};

        // The predicate is checked in a loop: a waiting thread may wake up without a notify,
        // or another thread may take the free slot first
        not_full_.wait(lock, [this] { return items_.size() < capacity_; });

        items_.push_back(std::move(item));
        lock.unlock();
        not_empty_.notify_one();
    }

    [[nodiscard]] bool try_push(T item) {
        std::unique_lock lock{mutex_};

        if (items_.size() >= capacity_) {
            return false;
        }

        items_.push_back(std::move(item));
        lock.unlock();
        not_empty_.notify_one();
        return true;
    }

    [[nodiscard]] T pop() {
        std::unique_lock lock{mutex_};
        not_empty_.wait(lock, [this] { return !items_.empty(); });

        T item = std::move(items_.front());
        items_.pop_front();
        lock.unlock();
        not_full_.notify_one();
        return item;
    }

    [[nodiscard]] std::size_t size() const {
        std::scoped_lock lock{mutex_};
        return items_.size();
    }

    [[nodiscard]] std::size_t capacity() const noexcept { return capacity_; }

private:
    mutable std::mutex mutex_;
    std::condition_variable not_full_;
    std::condition_variable not_empty_;
    std::deque<T> items_;
    std::size_t capacity_;
};

} // namespace workshop::concurrency
