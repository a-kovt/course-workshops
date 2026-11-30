# Settings shared by every target: language standard, warnings, threads and sanitizers

find_package(Threads REQUIRED)

set(WORKSHOP_SANITIZER "" CACHE STRING "Sanitizer to build with: thread, address or empty")

add_library(workshop_options INTERFACE)
add_library(workshop::options ALIAS workshop_options)

target_compile_features(workshop_options INTERFACE cxx_std_26)

target_compile_options(workshop_options INTERFACE
    $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra -Wpedantic -Wconversion -Wshadow>
    $<$<CXX_COMPILER_ID:MSVC>:/W4 /permissive->)

target_link_libraries(workshop_options INTERFACE Threads::Threads)

# MinGW keeps the terminal part of std::print in a separate library. Its static libstdc++ also
# defines the exception constructors that C++26 makes constexpr in the headers.
if(MINGW)
    target_link_libraries(workshop_options INTERFACE stdc++exp)
    target_link_options(workshop_options INTERFACE -Wl,--allow-multiple-definition)
endif()

if(WORKSHOP_SANITIZER)
    target_compile_options(workshop_options INTERFACE
        -fsanitize=${WORKSHOP_SANITIZER} -fno-omit-frame-pointer)
    target_link_options(workshop_options INTERFACE -fsanitize=${WORKSHOP_SANITIZER})
endif()
