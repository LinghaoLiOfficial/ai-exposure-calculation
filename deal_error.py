if __name__ == '__main__':
    import pandas as pd

    dataset_path = 'data/ai_exposure/new_result02.csv'
    dataset_num = 10
    output_path = 'data/ai_exposure/fix_new_result02.csv'

    paper_df = pd.read_csv(
        dataset_path,
        encoding='utf-8',
        index_col=False
    )
    n = 415265
    new_df = paper_df.iloc[n:, :]

    # 保存为新的完整 csv 文件
    new_df.to_csv(output_path, encoding='utf-8', index=False)

