cmake_minimum_required(VERSION 3.22.1)
project(aaz_native LANGUAGES CXX)

add_library(
    aaz_native
    SHARED
    aaz_fast_hash.cpp
)

target_compile_features(aaz_native PRIVATE cxx_std_17)
target_link_libraries(aaz_native log)
