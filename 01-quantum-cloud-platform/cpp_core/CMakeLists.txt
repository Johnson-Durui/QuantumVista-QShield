cmake_minimum_required(VERSION 3.16)
project(quantumvista_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(OpenMP)

add_library(quantumvista_core SHARED
    statevector_avx2.cpp
    stabilizer_bitpacked.cpp
    mps_engine.cpp
    pqc_ntt_engine.cpp
    surface_qec_engine.cpp
    spacetime_qec_engine.cpp
    qldpc_bposd_engine.cpp
    density_matrix_engine.cpp
    vqa_gradient_engine.cpp
    mpo_noisy_engine.cpp
    pauli_twirling_engine.cpp
    dmrg_and_tebd_engine.cpp
    fermion_fci_davidson.cpp
    magic_state_distill_engine.cpp
    bosonic_gkp_cat_engine.cpp
    rydberg_neutral_atom_engine.cpp
    fermion_hubbard_trotter.cpp
    floquet_time_crystal_engine.cpp
    quantum_boltzmann_qbm.cpp
    bose_hubbard_boson_sampling.cpp
    topological_majorana_braiding.cpp
    tensor_network_peps_2d.cpp
    quantum_chemistry_uccsd_engine.cpp
    qec_neural_mwpm_fusion.cpp
    quantum_annealing_spin_glass.cpp
    shor_ecdlp_grover_engine.cpp
)

if(MSVC)
    target_compile_options(quantumvista_core PRIVATE /utf-8 /W4 /WX /O2 /arch:AVX2 /openmp /EHsc)
else()
    target_compile_options(quantumvista_core PRIVATE -Wall -Wextra -Werror -O3)
    if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64")
        target_compile_options(quantumvista_core PRIVATE -mavx2 -mfma)
    endif()
    if(OpenMP_CXX_FOUND)
        target_link_libraries(quantumvista_core PRIVATE OpenMP::OpenMP_CXX)
    endif()
endif()
