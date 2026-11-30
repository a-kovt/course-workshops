add_library(workshop_philosophers
    src/fork.cpp
    src/strategies.cpp
    src/table.cpp)
add_library(workshop::philosophers ALIAS workshop_philosophers)

target_include_directories(workshop_philosophers PUBLIC include)
target_link_libraries(workshop_philosophers PUBLIC workshop::options)
