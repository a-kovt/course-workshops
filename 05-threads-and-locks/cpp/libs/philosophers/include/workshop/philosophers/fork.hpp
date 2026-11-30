#pragma once

#include <atomic>
#include <mutex>
#include <stop_token>

namespace workshop::philosophers {

inline constexpr int nobody = -1;

// A fork is a mutex that remembers who holds it, so a monitor can draw the wait-for graph
class Fork {
public:
    explicit Fork(int id) : id_{id} {}

    Fork(const Fork&) = delete("a fork is one shared resource");
    Fork& operator=(const Fork&) = delete("a fork is one shared resource");

    // Waits until the fork is free. Returns false if a stop is requested first.
    [[nodiscard]] bool take(int philosopher, std::stop_token stop);
    [[nodiscard]] bool try_take(int philosopher);
    void put_down();

    [[nodiscard]] int id() const noexcept { return id_; }
    [[nodiscard]] int holder() const noexcept { return holder_.load(); }

private:
    int id_;
    std::timed_mutex mutex_;
    std::atomic<int> holder_{nobody};
};

} // namespace workshop::philosophers
