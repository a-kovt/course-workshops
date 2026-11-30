#include <workshop/philosophers/fork.hpp>

#include <chrono>

namespace workshop::philosophers {

using namespace std::chrono_literals;

bool Fork::take(int philosopher, std::stop_token stop) {
    // Waiting in short slices keeps the wait blocking but lets a stop end it
    while (!stop.stop_requested()) {
        if (mutex_.try_lock_for(10ms)) {
            holder_.store(philosopher);
            return true;
        }
    }

    return false;
}

bool Fork::try_take(int philosopher) {
    if (!mutex_.try_lock()) {
        return false;
    }

    holder_.store(philosopher);
    return true;
}

void Fork::put_down() {
    holder_.store(nobody);
    mutex_.unlock();
}

} // namespace workshop::philosophers
