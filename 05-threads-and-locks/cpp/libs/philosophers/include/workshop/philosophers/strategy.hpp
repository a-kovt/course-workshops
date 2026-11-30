#pragma once

#include <workshop/philosophers/fork.hpp>

#include <chrono>
#include <memory>
#include <span>
#include <stop_token>
#include <string_view>

namespace workshop::philosophers {

struct Seat {
    int philosopher;
    Fork& left;
    Fork& right;

    // Time to reach the second fork after the first one. A longer reach makes a deadlock likelier.
    std::chrono::milliseconds reach;
};

// How a philosopher picks up the two forks
class Strategy {
public:
    virtual ~Strategy() = default;

    [[nodiscard]] virtual std::string_view name() const = 0;

    // Takes both forks of the seat. Returns false, holding nothing, if a stop is requested.
    [[nodiscard]] virtual bool pick_up(const Seat& seat, std::stop_token stop) = 0;

    virtual void put_down(const Seat& seat);
};

// naive, ordered, waiter, backoff
[[nodiscard]] std::span<const std::string_view> strategy_names();

[[nodiscard]] std::unique_ptr<Strategy> make_strategy(std::string_view name, int seats);

} // namespace workshop::philosophers
