add_library(workshop_observability
    src/logger.cpp
    src/pool_metrics.cpp
    src/table_monitor.cpp)
add_library(workshop::observability ALIAS workshop_observability)

target_include_directories(workshop_observability PUBLIC include)
target_link_libraries(workshop_observability
    PUBLIC
        workshop::options
        workshop::concurrency
        workshop::philosophers)
