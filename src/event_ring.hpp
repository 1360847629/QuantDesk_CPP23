#pragma once
#include <array>
#include <atomic>
#include <bit>
#include <cstddef>
#include <type_traits>

namespace quantdesk {
// Exactly one producer and one consumer. Slots are allocated once and reused.
template<typename T, std::size_t Capacity>
class EventRing {
    static_assert(std::has_single_bit(Capacity) && Capacity > 1);
    static_assert(std::atomic<std::size_t>::is_always_lock_free);
    static_assert(std::is_trivially_copyable_v<T>);
    alignas(64) std::atomic<std::size_t> head{0};
    alignas(64) std::atomic<std::size_t> tail{0};
    alignas(64) std::array<T,Capacity> slots{};
public:
    bool push(const T& item) noexcept {
        auto i=head.load(std::memory_order_relaxed);
        if (i-tail.load(std::memory_order_acquire)==Capacity) return false;
        slots[i&(Capacity-1)]=item;
        head.store(i+1,std::memory_order_release);
        return true;
    }
    bool pop(T& item) noexcept {
        auto i=tail.load(std::memory_order_relaxed);
        if (i==head.load(std::memory_order_acquire)) return false;
        item=slots[i&(Capacity-1)];
        tail.store(i+1,std::memory_order_release);
        return true;
    }
};
}
