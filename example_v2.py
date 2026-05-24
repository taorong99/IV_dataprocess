from IV_data_process.IVDataProcess_class import IVDataProcess
from IV_data_process.IV_dataprocess_aux import create_table, select_files
from IV_data_process.core import PipelineConfig


data_type, i_unit, v_unit = "IV", "A", "V"

# 文件路径列表，手动输入示例：
# file_paths = ["data1.csv", "data2.csv", "data3.csv", "data4.csv"]

# 使用对话框选择文件
file_paths = select_files()

# 可选：统一配置本轮分析流程
config = PipelineConfig(
    data_type=data_type,
    i_unit=i_unit,
    v_unit=v_unit,
)

ivs = []
for file_path in file_paths:
    try:
        iv = IVDataProcess(file_path, data_type, i_unit, v_unit)
        iv.run_pipeline(config) # 执行iv数据分析流程

        iv.plot_IV(linestyle="o", save_fig=False) # 绘制IV曲线
        iv.plot_Ic_spread(save_fig=False) # 绘制Ic分布图

        ivs.append(iv)
    except Exception:
        print(f"文件 {file_path} 处理失败")
        continue

if ivs:
    create_table(ivs, save_table=False)
