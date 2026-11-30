#include <workshop/philosophers/table.hpp>

#include <algorithm>
#include <random>
#include <stdexcept>
#include <thread>

namespace workshop::philosophers {

using namespace std::chrono_literals;

namespace {

constexpr auto tick = 100ms;
constexpr auto deadlock_after = 1s;

std::chrono::milliseconds around(std::chrono::milliseconds base, std::minstd_rand& random) {
    std::uniform_int_distribution<std::int64_t> spread{base.count() / 2, base.count() * 3 / 2};
    return std::chrono::milliseconds{spread(random)};
}

} // namespace

std::vector<int> find_wait_cycle(const Snapshot& snapshot) {
    const auto seats = static_cast<int>(snapshot.states.size());

    // Philosopher i sits between fork i and fork i + 1. A hungry philosopher waits for whichever
    // of the two forks someone else holds.
    auto waits_for = [&](int philosopher) {
        for (const int fork : {philosopher, (philosopher + 1) % seats}) {
            const int holder = snapshot.fork_holders[static_cast<std::size_t>(fork)];
            if (holder != nobody && holder != philosopher) {
                return holder;
            }
        }
        return nobody;
    };

    for (int start = 0; start < seats; ++start) {
        std::vector<int> path;
        int current = start;

        while (snapshot.states[static_cast<std::size_t>(current)] == State::hungry) {
            if (const auto seen = std::ranges::find(path, current); seen != path.end()) {
                return {seen, path.end()};
            }

            path.push_back(current);
            current = waits_for(current);
            if (current == nobody) {
                break;
            }
        }
    }

    return {};
}

Table::Table(int seats, std::unique_ptr<Strategy> strategy, Timing timing)
    : strategy_{std::move(strategy)}, timing_{timing}, states_(static_cast<std::size_t>(seats)),
      meals_(static_cast<std::size_t>(seats)), longest_wait_ms_(static_cast<std::size_t>(seats)),
      hungry_since_(static_cast<std::size_t>(seats)) {
    if (seats < 2) {
        throw std::invalid_argument{"a table needs at least two seats"};
    }

    for (int fork = 0; fork < seats; ++fork) {
        forks_.push_back(std::make_unique<Fork>(fork));
    }
}

Report Table::run(std::chrono::milliseconds duration, TableObserver* observer) {
    started_ = std::chrono::steady_clock::now();
    const auto deadline = started_ + duration;

    std::stop_source stop;
    std::vector<std::jthread> philosophers;
    for (int philosopher = 0; philosopher < seats(); ++philosopher) {
        philosophers.emplace_back([this, philosopher, token = stop.get_token()] {
            dine(philosopher, token);
        });
    }

    Report report{.strategy = std::string{strategy_->name()}};
    auto cycle_since = std::chrono::steady_clock::time_point::max();

    while (std::chrono::steady_clock::now() < deadline) {
        std::this_thread::sleep_for(tick);

        const auto now = std::chrono::steady_clock::now();
        const auto picture = snapshot();
        if (observer) {
            observer->on_tick(picture);
        }

        // A cycle that lasts across many ticks is a deadlock, not two philosophers passing by
        const auto cycle = find_wait_cycle(picture);
        if (cycle.empty()) {
            cycle_since = std::chrono::steady_clock::time_point::max();
        } else if (cycle_since == std::chrono::steady_clock::time_point::max()) {
            cycle_since = now;
        } else if (now - cycle_since >= deadlock_after) {
            report.deadlock = true;
            if (observer) {
                observer->on_deadlock(picture, cycle);
            }
            break;
        }
    }

    // A philosopher who is still hungry has been waiting until now
    const auto final = snapshot();
    const auto stopped = std::chrono::steady_clock::now();
    for (std::size_t seat = 0; seat < final.states.size(); ++seat) {
        std::chrono::milliseconds wait{longest_wait_ms_[seat].load()};
        if (final.states[seat] == State::hungry) {
            wait = std::max(wait, std::chrono::duration_cast<std::chrono::milliseconds>(
                                      stopped - hungry_since_[seat].load()));
        }
        report.longest_wait.push_back(wait);
    }
    report.elapsed = final.elapsed;
    report.meals = final.meals;

    stop.request_stop();
    philosophers.clear();

    return report;
}

Snapshot Table::snapshot() const {
    Snapshot picture{
        .elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - started_),
    };

    for (std::size_t seat = 0; seat < forks_.size(); ++seat) {
        picture.states.push_back(states_[seat].load());
        picture.fork_holders.push_back(forks_[seat]->holder());
        picture.meals.push_back(meals_[seat].load());
    }

    return picture;
}

void Table::dine(int philosopher, std::stop_token stop) {
    const auto index = static_cast<std::size_t>(philosopher);
    const Seat seat{
        .philosopher = philosopher,
        .left = *forks_[index],
        .right = *forks_[(index + 1) % forks_.size()],
        .reach = timing_.reach,
    };
    std::minstd_rand random{static_cast<unsigned>(philosopher) + 1};

    while (!stop.stop_requested()) {
        states_[index] = State::thinking;
        std::this_thread::sleep_for(around(timing_.think, random));

        const auto hungry_since = std::chrono::steady_clock::now();
        hungry_since_[index] = hungry_since;
        states_[index] = State::hungry;
        if (!strategy_->pick_up(seat, stop)) {
            break;
        }

        const auto waited = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now() - hungry_since);
        longest_wait_ms_[index] = std::max(longest_wait_ms_[index].load(), waited.count());

        states_[index] = State::eating;
        ++meals_[index];
        std::this_thread::sleep_for(around(timing_.eat, random));
        strategy_->put_down(seat);
    }

    states_[index] = State::thinking;
}

} // namespace workshop::philosophers
