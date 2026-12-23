# Alternative to build_native.py for people who prefer CMake.
#   cmake -S cpp_core -B build && cmake --build build --config Release
# Then point QUANTUMVISTA_LIB at the library, or copy it into quantumvista/_native/.
# The library is portable by default; QV_NATIVE tunes it for this CPU.
cmake_minimum_required(VERSION 3.16)
project(quantumvista_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

option(QV_NATIVE "Optimise for the build machine (not portable)" OFF)
option(QV_OPENMP "Use OpenMP threads" OFF)
option(QV_STRICT "Treat warnings as errors" OFF)

add_library(quantumvista_core SHARED
    statevector.cpp
    stabilizer_bitpacked.cpp
    density_matrix_engine.cpp
    mpo_noisy_engine.cpp
    mps_engine.cpp
    tebd_spin_chain.cpp
    lanczos_pauli.cpp
    vqa_gradient_engine.cpp
    surface_qec_engine.cpp
    phenomenological_qec.cpp
    qldpc_bposd_engine.cpp
    grover_search.cpp
    shor_ecdlp.cpp
)
target_include_directories(quantumvista_core PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})

if(MSVC)
    target_compile_options(quantumvista_core PRIVATE /utf-8 /W4 /permissive- /EHsc)
    if(QV_NATIVE)
        target_compile_options(quantumvista_core PRIVATE /arch:AVX2)
    endif()
    if(QV_STRICT)
        target_compile_options(quantumvista_core PRIVATE /WX)
    endif()
else()
    target_compile_options(quantumvista_core PRIVATE -Wall -Wextra)
    if(QV_NATIVE)
        target_compile_options(quantumvista_core PRIVATE -march=native)
    endif()
    if(QV_STRICT)
        target_compile_options(quantumvista_core PRIVATE -Werror)
    endif()
endif()

if(QV_OPENMP)
    find_package(OpenMP REQUIRED)
    target_link_libraries(quantumvista_core PRIVATE OpenMP::OpenMP_CXX)
endif()
