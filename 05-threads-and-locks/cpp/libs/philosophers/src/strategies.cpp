#include <workshop/philosophers/strategy.hpp>

#include <array>
#include <format>
#include <random>
#include <semaphore>
#include <stdexcept>
#include <thread>

namespace workshop::philosophers {

using namespace std::chrono_literals;

namespace {

// Left fork, then right fork. All philosophers can hold their left fork at once and wait for the
// right one forever: mutual exclusion, hold and wait, no preemption and a circular wait.
class Naive final : public Strategy {
public:
    std::string_view name() const override { return "naive"; }

    bool pick_up(const Seat& seat, std::stop_token stop) override {
        if (!seat.left.take(seat.philosopher, stop)) {
            return false;
        }

        std::this_thread::sleep_for(seat.reach);

        if (!seat.right.take(seat.philosopher, stop)) {
            seat.left.put_down();
            return false;
        }

        return true;
    }
};

// The fork with the smaller id first. A global order of resources breaks the circular wait.
class Ordered final : public Strategy {
public:
    std::string_view name() const override { return "ordered"; }

    bool pick_up(const Seat& seat, std::stop_token stop) override {
        auto [first, second] = seat.left.id() < seat.right.id()
                                    ? std::pair<Fork&, Fork&>{seat.left, seat.right}
                                    : std::pair<Fork&, Fork&>{seat.right, seat.left};

        if (!first.take(seat.philosopher, stop)) {
            return false;
        }

        std::this_thread::sleep_for(seat.reach);

        if (!second.take(seat.philosopher, stop)) {
            first.put_down();
            return false;
        }

        return true;
    }
};

// A waiter lets at most N - 1 philosophers reach for forks, so at least one gets both
class Waiter final : public Strategy {
public:
    explicit Waiter(int seats) : places_{seats - 1} {}

    std::string_view name() const override { return "waiter"; }

    bool pick_up(const Seat& seat, std::stop_token stop) override {
        while (!places_.try_acquire_for(10ms)) {
            if (stop.stop_requested()) {
                return false;
            }
        }

        if (naive_.pick_up(seat, stop)) {
            return true;
        }

        places_.release();
        return false;
    }

    void put_down(const Seat& seat) override {
        Strategy::put_down(seat);
        places_.release();
    }

private:
    std::counting_semaphore<> places_;
    Naive naive_;
};

// Take the left fork, try the right one, and if it is busy put the left one back and retry after
// a random pause. Nobody holds a fork while waiting, but an unlucky philosopher may starve.
class Backoff final : public Strategy {
public:
    std::string_view name() const override { return "backoff"; }

    bool pick_up(const Seat& seat, std::stop_token stop) override {
        thread_local std::minstd_rand random{std::random_device{}()};
        std::uniform_int_distribution<int> pause_ms{1, 20};

        while (seat.left.take(seat.philosopher, stop)) {
            std::this_thread::sleep_for(seat.reach);

            if (seat.right.try_take(seat.philosopher)) {
                return true;
            }

            seat.left.put_down();
            std::this_thread::sleep_for(std::chrono::milliseconds{pause_ms(random)});
        }

        return false;
    }
};

constexpr std::array<std::string_view, 4> names{"naive", "ordered", "waiter", "backoff"};

} // namespace

void Strategy::put_down(const Seat& seat) {
    seat.right.put_down();
    seat.left.put_down();
}

std::span<const std::string_view> strategy_names() { return names; }

std::unique_ptr<Strategy> make_strategy(std::string_view name, int seats) {
    if (name == "naive") {
        return std::make_unique<Naive>();
    }
    if (name == "ordered") {
        return std::make_unique<Ordered>();
    }
    if (name == "waiter") {
        return std::make_unique<Waiter>(seats);
    }
    if (name == "backoff") {
        return std::make_unique<Backoff>();
    }

    throw std::invalid_argument{std::format("unknown strategy '{}'", name)};
}

} // namespace workshop::philosophers
