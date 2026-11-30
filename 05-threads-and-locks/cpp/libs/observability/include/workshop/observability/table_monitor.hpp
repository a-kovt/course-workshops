#pragma once

#include <workshop/observability/logger.hpp>
#include <workshop/philosophers/table.hpp>

#include <span>
#include <vector>

namespace workshop::observability {

// Prints the state of every philosopher on each tick (T thinking, H hungry, E eating)
// and the wait-for cycle when the table deadlocks
class TableMonitor final : public philosophers::TableObserver {
public:
    explicit TableMonitor(bool print_ticks) : print_ticks_{print_ticks} {}

    void on_tick(const philosophers::Snapshot& snapshot) override;
    void on_deadlock(const philosophers::Snapshot& snapshot,
                     const std::vector<int>& cycle) override;

private:
    bool print_ticks_;
    Logger log_{"table"};
};

void print_report(const philosophers::Report& report);

// One row per strategy with total meals, fairness, longest wait and deadlock
void print_comparison(std::span<const philosophers::Report> reports);

} // namespace workshop::observability
