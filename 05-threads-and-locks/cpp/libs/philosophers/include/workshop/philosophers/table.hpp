#pragma once

#include <workshop/philosophers/fork.hpp>
#include <workshop/philosophers/strategy.hpp>

#include <atomic>
#include <chrono>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace workshop::philosophers {

enum class State : std::uint8_t { thinking, hungry, eating };

struct Timing {
    std::chrono::milliseconds think{40};
    std::chrono::milliseconds eat{40};
    std::chrono::milliseconds reach{10};
};

// A consistent-enough picture of the table at one moment, read without stopping anyone
struct Snapshot {
    std::chrono::milliseconds elapsed{};
    std::vector<State> states{};
    std::vector<int> fork_holders{};
    std::vector<std::int64_t> meals{};
};

struct Report {
    std::string strategy{};
    std::chrono::milliseconds elapsed{};
    std::vector<std::int64_t> meals{};
    std::vector<std::chrono::milliseconds> longest_wait{};
    bool deadlock = false;
};

// Hooks for monitoring. The table calls them from the thread that runs the dinner.
class TableObserver {
public:
    virtual ~TableObserver() = default;

    virtual void on_tick(const Snapshot& /*snapshot*/) {}
    virtual void on_deadlock(const Snapshot& /*snapshot*/, const std::vector<int>& /*cycle*/) {}
};

// Philosophers in a wait-for cycle: each one is hungry and waits for a fork held by the next.
// Empty if there is no cycle.
[[nodiscard]] std::vector<int> find_wait_cycle(const Snapshot& snapshot);

class Table {
public:
    Table(int seats, std::unique_ptr<Strategy> strategy, Timing timing = {});

    Table(const Table&) = delete("a table owns its forks");
    Table& operator=(const Table&) = delete("a table owns its forks");

    // Runs the dinner until the time is up or a wait-for cycle lasts longer than a second
    [[nodiscard]] Report run(std::chrono::milliseconds duration, TableObserver* observer = nullptr);

    [[nodiscard]] Snapshot snapshot() const;
    [[nodiscard]] int seats() const noexcept { return static_cast<int>(forks_.size()); }

private:
    void dine(int philosopher, std::stop_token stop);

    std::unique_ptr<Strategy> strategy_;
    Timing timing_;
    std::vector<std::unique_ptr<Fork>> forks_;
    std::vector<std::atomic<State>> states_;
    std::vector<std::atomic<std::int64_t>> meals_;
    std::vector<std::atomic<std::int64_t>> longest_wait_ms_;
    std::vector<std::atomic<std::chrono::steady_clock::time_point>> hungry_since_;
    std::chrono::steady_clock::time_point started_;
};

} // namespace workshop::philosophers
